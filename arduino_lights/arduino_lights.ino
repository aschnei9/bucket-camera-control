#include <SPI.h>
#include <Ethernet.h>
#include <EthernetUdp.h>
#include <Udp.h>

// CONSTANTS
const byte mac[] = {0x2C, 0xF7, 0xF1, 0x1F, 0xE9, 0xB3};
byte serverAddress[] = { , , , };
unsigned int PORT = ;

// Declare upfront IP and port
EthernetUDP UDPClientSocket;

void setup() {

  Serial.begin(9600);

  // Start Ethernet connection
  if (Ethernet.begin(mac) == 0) {
    Serial.println("Failed to configure Ethernet using DHCP");
    while (true) {
      delay(1000);
    }
  }

  // Print your IP address
  Serial.print("IP address, subnetMask and gatewayIP: ");
  Serial.println(Ethernet.localIP());
  Serial.println(Ethernet.subnetMask());
  Serial.println(Ethernet.gatewayIP());  

  delay(1000);
}

void loop() {
  // loop over to turn on or off
  for (int index = 0; index < 10; index++) {

    // Prepare socket
    UDPClientSocket.begin(PORT);
    if(UDPClientSocket.beginPacket(serverAddress, 9760) == 0){
      Serial.println("beginPacket failed");
    } else {
      Serial.println("beginPacket success");
    }
  
    // OFF or ON
    if (index % 2 == 0) {
    UDPClientSocket.write("{\"SetCh1\":\"OFF\"}");
    } else {
      UDPClientSocket.write("{\"SetCh1\":\"ON\"}");
    }

    // check send status
    if(UDPClientSocket.endPacket() == 0){
      Serial.println("reply send failed");
    } else {
      Serial.println("reply send success");
    }

    
    

    delay(1000);
  }
}
