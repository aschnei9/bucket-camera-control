import socket
import time

# PLEASE CHANGE THESE
# CONSTANTS
IP = ""
PORT = 


# Declare upfront ip and port
serverAddressPort   = (IP, PORT)

# Just loop and turn off and on lights
for index in range(10):

    # print loop index
    print(f'index {index} index%2 {index%2}', flush=True)
    if index%2 == 0:
        msgFromClient       = '{"SetCh1":"OFF"}'
    else:
        msgFromClient       = '{"SetCh1":"ON"}'
    bytesToSend         = str.encode(msgFromClient)


    # Create a UDP socket at client side
    UDPClientSocket = socket.socket(family=socket.AF_INET, type=socket.SOCK_DGRAM)
    # UDPClientSocket.settimeout(0.1)

    # Send to server using created UDP socket
    UDPClientSocket.sendto(bytesToSend, serverAddressPort)

    # sleep 10 seconds to see lights flicker
    time.sleep(10)
