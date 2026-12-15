from datetime import datetime
import subprocess
import threading
import socket
import shutil
import pytz
import smbus2
import time
import os

import smbclient

KERMIT_SERVER = "kermit.med.yale.internal"
KERMIT_SHARE = "kermit"
KERMIT_CREDENTIALS_FILE = os.path.join(os.path.dirname(__file__), ".kermit_credentials")
_kermit_session_ready = False
_kermit_session_lock = threading.Lock()

timezone = pytz.timezone('America/Chicago')

def get_hostname():
    return socket.gethostname()

def get_str_now():
    current_time = datetime.now(timezone)
    str_time = current_time.strftime("%Y-%m-%d_%H-%M-%S")
    return str_time

def write_log(log_file, msg):
    with open(log_file, 'a') as file:
        file.write(msg)

def create_dir(upload_dir):
    try:
        result = subprocess.run(
            ["ssh", "jimmy.zhong@marvin.wustl.edu", f"mkdir -p {upload_dir}"], 
            check=True  # This will raise an exception if the command fails
        )
    except subprocess.CalledProcessError as e:
        print(result)
        print(f"Failed to create upload directory {upload_dir}. Error: {e}\n")
    except Exception as e:
        print(result)
        print(f"Unexpected error: {e}\n")

def upload_file_helper(file, log_file, destination, remove=True):
    try:
        result = subprocess.run(
            ["scp", file, f"jimmy.zhong@marvin.wustl.edu:{destination}"], 
            check=True  # This will raise an exception if the command fails
        )
        msg = f"{file} uploaded successfully to {destination}"
        if remove:
            subprocess.run(["rm", file], check=True)
            write_log(log_file, f"{msg}. Removed!!! \n")
        else:
            write_log(log_file, f"{msg}.\n")
    except subprocess.CalledProcessError as e:
        write_log(log_file, f"Failed to upload {file}. Error: {e}\n")
    except Exception as e:
        write_log(log_file, f"Unexpected error: {e}\n")

def upload_file(file, log_file, destination, remove=True):
    ''' Records a video and starts an upload in a separate thread while continuing recording. '''
    upload_thread = threading.Thread(target=upload_file_helper, args=(file, log_file, destination, remove))
    upload_thread.start()
    upload_thread.join() # Ensure the main thread waits for the upload to complete

def _kermit_credentials():
    creds = {}
    with open(KERMIT_CREDENTIALS_FILE) as f:
        for line in f:
            if "=" in line:
                key, value = line.strip().split("=", 1)
                creds[key] = value
    return creds["username"], creds["password"]

def _ensure_kermit_session():
    ''' Guarded by a lock: upload_file_smb fires one short-lived thread per file, and two
    rotations' worth of files (video + per-frame CSV) can hit this within the same
    instant, which raced on session registration (SpnegoError) before this lock. '''
    global _kermit_session_ready
    if not _kermit_session_ready:
        with _kermit_session_lock:
            if not _kermit_session_ready:
                username, password = _kermit_credentials()
                smbclient.register_session(KERMIT_SERVER, username=username, password=password)
                _kermit_session_ready = True

def _reset_kermit_session():
    ''' Drop cached SMB connections so the next attempt reconnects from scratch. A dropped
    tree/session (e.g. STATUS_NETWORK_NAME_DELETED) otherwise stays cached and every retry
    fails the same way. Other in-flight uploads on the same connection may fail too; they
    retry themselves. '''
    global _kermit_session_ready
    with _kermit_session_lock:
        try:
            smbclient.reset_connection_cache()
        except Exception:
            pass
        _kermit_session_ready = False

def upload_file_smb_helper(file, log_file, remote_subdir, remove=True, attempts=3, retry_wait_s=10):
    ''' Copies to "<name>.part" on Kermit, checks the remote size matches the local size, then
    renames to the final name -- so a final-named file on Kermit is always complete (a failed
    transfer can only ever leave a .part behind). Retries with a fresh connection on failure.
    The local file is removed only after a verified upload. Returns True on success. '''
    remote_dir = f"\\\\{KERMIT_SERVER}\\{KERMIT_SHARE}\\{remote_subdir}"
    remote_path = f"{remote_dir}\\{os.path.basename(file)}"
    part_path = remote_path + ".part"
    for attempt in range(1, attempts + 1):
        try:
            local_size = os.path.getsize(file)
            _ensure_kermit_session()
            smbclient.makedirs(remote_dir, exist_ok=True)
            with open(file, "rb") as src, smbclient.open_file(part_path, mode="wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            remote_size = smbclient.stat(part_path).st_size
            if remote_size != local_size:
                raise IOError(f"size mismatch after copy: local {local_size}, remote {remote_size}")
            smbclient.replace(part_path, remote_path)
            msg = f"{file} uploaded successfully to {remote_path} ({local_size} bytes, verified)"
            if remove:
                os.remove(file)
                write_log(log_file, f"{msg}. Removed!!! \n")
            else:
                write_log(log_file, f"{msg}.\n")
            return True
        except Exception as e:
            write_log(log_file, f"Failed to upload {file} to {remote_path} (attempt {attempt}/{attempts}). Error: {e}\n")
            if attempt < attempts:
                _reset_kermit_session()
                time.sleep(retry_wait_s * attempt)
    return False

def upload_file_smb(file, log_file, remote_subdir, remove=True):
    ''' Uploads to the Kermit SMB share in a background (non-blocking) thread, so a chunk
    upload doesn't stall recording of the next chunk. Removes the local file only on success;
    a failed upload leaves the file in place for the next run/manual retry to pick up.
    Requires a KERMIT_CREDENTIALS_FILE (".kermit_credentials" next to this file, gitignored)
    with two lines: "username=..." and "password=...". Returns the Thread -- a daemon thread
    is killed outright the instant the process exits, so a caller uploading at shutdown must
    join() the returned thread (with a timeout) instead of just sleeping an arbitrary amount,
    or the process can exit mid-upload and silently drop the file. '''
    upload_thread = threading.Thread(target=upload_file_smb_helper, args=(file, log_file, remote_subdir, remove), daemon=True)
    # Note: upload_file_smb_helper retries up to 3x (with 10s/20s waits), so a caller joining
    # at shutdown should allow several minutes, not seconds.
    upload_thread.start()
    return upload_thread

MPR121_SOFTRESET = 0x80
MPR121_ECR = 0x5E
MPR121_DEBOUNCE = 0x5B
MPR121_CONFIG1 = 0x5C
MPR121_CONFIG2 = 0x5D
MPR121_TOUCHTH_0 = 0x41
MPR121_RELEASETH_0 = 0x42
TOUCH_STATUS = 0x00

def write_register(i2c_addr, address, value, bus_num):
    bus = smbus2.SMBus(bus_num)
    bus.write_byte_data(i2c_addr, address, value)

def read_touch_status(i2c_addr, bus_num):
    bus = smbus2.SMBus(bus_num)
    status = bus.read_word_data(i2c_addr, TOUCH_STATUS)
    print(f"I sense: {format(status, 'b')}")
    return status

def reset_mpr121(i2c_addr, bus_num):
    write_register(i2c_addr, MPR121_SOFTRESET, 0x63, bus_num)
    time.sleep(0.1)
    for i in range(0x2B, 0x40):
        write_register(i2c_addr, i, 0x00, bus_num)
    write_register(i2c_addr, MPR121_ECR, 0x00, bus_num)
    for i in range(12):
        write_register(i2c_addr, MPR121_TOUCHTH_0 + 2 * i, 10, bus_num)  # !!! our modified threshold, default is 12
        write_register(i2c_addr, MPR121_RELEASETH_0 + 2 * i, 6, bus_num)  # Default release threshold
    # Set debounce and filter settings to default
    write_register(i2c_addr, MPR121_DEBOUNCE, 0x11, bus_num)  # Touch debounce = 1, release debounce = 1
    write_register(i2c_addr, MPR121_CONFIG1, 0x10, bus_num)   # FFI = 00, CDC = 16
    write_register(i2c_addr, MPR121_CONFIG2, 0x20, bus_num)   # CDT = 001, SFI = 00, ESI = 0
    write_register(i2c_addr, MPR121_ECR, 0x8F, bus_num)  # Enable all electrodes

def check_no_touch(sensor_addr, bus_num):
    status = read_touch_status(sensor_addr, bus_num)
    if status == 0:
        print(f"All rungs correctly shows no touch. Good!")
        return 0
    else:
        print(f"Error: some rungs shows touch.")
        return 1

def validate_rungs(sensor_addr, side, bus_num):
    print("Don't touch any rungs~")
    check_no_touch(sensor_addr, bus_num)
    for rung_index in range(10):
        while True:
            input(f"Please only touch rung {rung_index}{side}. Press Enter when your hand is on it.")
            status = read_touch_status(sensor_addr, bus_num)
            if status & (1 << rung_index):
                print(f"Rung {rung_index} detected touch. Good!")
                break # Move to the next rung
            else:
                print(f"Rung {rung_index} did not detect touch. I sense: {format(status, 'b')}")
                continue  # Retry the same rung
    input(f"Don't touch any rungs. Press Enter when ready~")
    touched = check_no_touch(sensor_addr, bus_num)
    if not touched:
        print("Validation completed successfully.")
