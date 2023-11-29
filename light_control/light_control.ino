#include <Ethernet.h>
#include <EthernetUdp.h>
#include <SPI.h>

// Network settings
const byte mac[] = {0x2C, 0xF7, 0xF1, 0x1F, 0xE9, 0xB3};
IPAddress ip(128, 252, 76, 143);
unsigned int port = 9760;

// An EthernetUDP instance to let us send and receive packets over UDP
EthernetUDP Udp;

char packet1 = '{"SetCh1":"OFF"}';
char packet2 = '{"SetCh1":"ON"}';
char packet3 = '{"SetCh1":"74"}';

void setup() {
  // Initialize Ethernet
  Ethernet.begin(mac);

  // // Open serial communications and wait for port to open:
  Serial.begin(9600);
  while (!Serial) {
    ; // wait for serial port to connect. Needed for native USB port only
  }

  // Check for Ethernet hardware present
  if (Ethernet.hardwareStatus() == EthernetNoHardware) {
    Serial.println("Ethernet shield was not found.  Sorry, can't run without hardware. :(");
    while (true) {
      delay(1); // do nothing, no point running without Ethernet hardware
    }
  }
  else if (Ethernet.hardwareStatus() == EthernetW5500) {
    Serial.println("W5500 Ethernet controller detected.");
  }

  // start UDP
  Udp.begin(port);

}

void loop() {
  // Create a UDP socket at client side
  // UDPClientSocket = socket.socket(family=socket.AF_INET, type=socket.SOCK_DGRAM)

  // Send the first ASCII string
  // UDPClientSocket.sendto(packet1, port)
  // Udp.beginPacket(ip, port);
  // Udp.write(packet1);
  // Udp.endPacket();
  Udp.beginPacket(ip, port);
  Udp.write(packet1);
  Udp.endPacket();
  Serial.println("Turning off light.");
  Serial.print("to IP address ");
    for (int i=0; i < 4; i++) {
      Serial.print(ip[i], DEC);
      if (i < 3) {
        Serial.print(".");
      }
    }
    Serial.print(", to port ");
    Serial.println(port);

  // Delay for 1 second
  delay(1000);

  // Send the second ASCII string
  // UDPClientSocket.sendto(packet2, port)
  Udp.beginPacket(ip, port);
  Udp.write(packet2);
  Udp.endPacket();

  // Send the third ASCII string
  // UDPClientSocket.sendto(packet2, port)
  Udp.beginPacket(ip, port);
  Udp.write(packet3);
  Udp.endPacket();
  Serial.println("Turning on light.");
  
  // Delay for 1 second
  delay(1000);
}