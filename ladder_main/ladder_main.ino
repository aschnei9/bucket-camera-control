// Libraries
#include <Wire.h>
#include <math.h>
#include "Adafruit_MPR121.h"

// Pin definitions
#define beam1PinVoltage 5   // Digital pin 5 is wired to Optocoupler #1 (Beam break #1)
#define beam2PinVoltage 7   // Digital pin 7 is wired to Optocoupler #2 (Beam break #2)
#define beam3PinVoltage 9   // Digital pin 9 is wired to Optocoupler #3 (Beam break #3)
#define outputPinDay 2  // Digital pin 2 is for daytime lights, wired to SSR, which sense 5V when HIGH
#define outputPinNight 3  // Digital pin 3 is for IR lights, wired to SSR, which sense 5V when HIGH
#ifndef _BV
#define _BV(bit) (1 << (bit))
#endif

// You can have up to 4 on one i2c bus but one is enough for testing!
Adafruit_MPR121 cap1 = Adafruit_MPR121();
Adafruit_MPR121 cap2 = Adafruit_MPR121();

// defining variables
uint16_t lasttouched1 = 0; // variable for last capacitive touch sensor touched on board #1
uint16_t lasttouched2 = 0; // variable for last capacitive touch sensor touched on board #2
uint16_t currtouched = 0; // variable for the capacitive touch sensor that is currently touched on board #1
int photocellPin = 8;     // Photocell analogue input on arduino, in this case using analog in 8
int photocellReading;     // Analog reading from resistor divider (arbitrary units)
int minimumBlinkInterval = 5000;   // minimum interval at which to blink (milliseconds)
int beamFirst = 0;                 // declare a variable that will track the first beam that is broken
const int rungNumber = 10;         // Number of rungs on the ladder
const int arrayLength = 500;        // Number of cycles that the array is able to store
int touchCountArray[arrayLength];  // creating array to store touch readings, initialized to all zeros
int currentIndex = 0;              // Index for the current reading stored in array
bool lightsOn = false;             // variable to indicate if the ambient room lights are on
bool ladderOn = false;             // if mouse is on the ladder
unsigned long currentMillis = 0;   //timestamp variable, will be a counter
unsigned long previousMillis = 0;
bool lightOutput = LOW;   // Declare your output variabe
bool ladderChoice = LOW;
// Define the states for the LED light in response to beam break

enum class State {
  IDLE,   //default condition, lights off
  SHORT,  //two endbeams are broken, light's turned on temporarily
  LONG,   //two endbeams and centerbeam are both broken, light's turned on for a prolonged period of time
};

// Declare the state variable
State state = State::IDLE;

void setup() {
  pinMode(beam1PinVoltage, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 5 is HIGH if circuit is switched off!
  pinMode(beam2PinVoltage, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 7 is HIGH if circuit is switched off!
  pinMode(beam3PinVoltage, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 9 is HIGH if circuit is switched off!
  Serial.begin(9600);                      // Init serial connection
  Serial.println("Setting up!");
  Serial.println("Basic MOSFET Driver Test");
  pinMode(outputPinDay, OUTPUT);
  pinMode(outputPinNight, OUTPUT);
  while (!Serial) {  // needed to keep leonardo/micro from starting too fast!
    delay(10);
  }

  Serial.println("Adafruit MPR121 Capacitive Touch sensor #1 test");
  // Default address is 0x5A, if ADDR is tied to 3.3V its 0x5B
  // If tied to SDA its 0x5C and if SCL then 0x5D
  if (!cap1.begin(0x5A)) {
    Serial.println("MPR121 board #1 not found, check wiring?");
    while (1)
      ;
  }
  Serial.println("MPR121 board #1 found!");

  Serial.println("Adafruit MPR121 Capacitive Touch sensor #2 test");
  // Default address is 0x5A, if tied to 3.3V its 0x5B
  // If tied to SDA its 0x5C and if SCL then 0x5D
  if (!cap2.begin(0x5B)) {
    Serial.println("MPR121 board #2 not found, check wiring?");
    while (1)
      ;
  }
  Serial.println("MPR121 board #2 found!");

  pinMode(22, OUTPUT);  //1
  pinMode(23, OUTPUT);  //2
  pinMode(24, OUTPUT);  //3
  pinMode(25, OUTPUT);  //4
  pinMode(26, OUTPUT);  //5
  pinMode(27, OUTPUT);  //6
  pinMode(28, OUTPUT);  //7
  pinMode(29, OUTPUT);  //8
  pinMode(30, OUTPUT);  //9
  pinMode(31, OUTPUT);  //10
  pinMode(32, OUTPUT);  //BOARD #1 OR BOARD #2. Board #1 with 0x5A address are HIGH, Board #2 rungs with 0x5B address are LOW
  pinMode(33, OUTPUT);  //output for IDLE state
  pinMode(34, OUTPUT);  //output for SHORT
  pinMode(35, OUTPUT);  //output for LONG
}

void loop() {
  // Update the timestamp
  currentMillis = millis();  // Update the timestamp every millisecond

  // assay whether the ambient lights are on
  light_assay();

  //getting capacitive touch input for the board that has been selected for this cycle
  if (ladderChoice == HIGH) {
    capacitive_touch(cap1, lasttouched1);
  }
  else if (ladderChoice == LOW) {
    capacitive_touch(cap2, lasttouched2);
  }

  // Update the light states
  updateStateMachine();

  // Set the light output
  if (lightsOn == true) {
  digitalWrite(outputPinDay, lightOutput);
  digitalWrite(outputPinNight, lightOutput);
  }
  else if (lightsOn == false) {
  digitalWrite(outputPinNight, !lightOutput);
  digitalWrite(outputPinNight, lightOutput);
  }

  // Change the ladder output state (either will be front rungs if HIGH or back rungs if LOW)
  ladderChoice = !ladderChoice;
  digitalWrite(32, ladderChoice);

delay(1);

} 

//code for switching between states
void updateStateMachine() {
  bool beam1Broken = digitalRead(beam1PinVoltage);  // read state of beam #1
  bool beam2Broken = digitalRead(beam2PinVoltage);  // read state of beam #2
  bool beam3Broken = digitalRead(beam3PinVoltage);  // read state of beam #3
  
  switch (state) {
    case State::IDLE: 
      digitalWrite(33, HIGH);
      digitalWrite(34, LOW);
      digitalWrite(35, LOW);
      lightOutput = LOW;

      // If the endbeam or centerbeam switch their logic, then change the state from idle to short
      if (beam1Broken && ladderOn == 0) {
        beamFirst = 1;
        state = State::SHORT;
        previousMillis = currentMillis;
      }
      
      if (beam3Broken && ladderOn == 0) {
        beamFirst = 3;
        state = State::SHORT;
        previousMillis = currentMillis;
      }
      break;

    case State::SHORT:
      lightOutput = HIGH;
      digitalWrite(33, LOW);
      digitalWrite(34, HIGH);
      digitalWrite(35, LOW);
      // If the timestamp becomes greater than time 1, return to idle
      if (currentMillis - previousMillis >= minimumBlinkInterval && ladderOn == 0) {
        state = State::IDLE;
      }

      // If centerbeam switch its logic and either of the start beams was already triggered
      if (beam2Broken && beamFirst == 1) {
        state = State::LONG;
        previousMillis = currentMillis;
      }

      if (beam2Broken && beamFirst == 3) {
        state = State::LONG;
        previousMillis = currentMillis;
      }
      break;

    case State::LONG:
      // Start lights or stop lights 
      digitalWrite(33, LOW);
      digitalWrite(34, LOW);
      digitalWrite(35, HIGH);
      lightOutput = HIGH;
      
      // If the endbeams switch their logic indicating a complete cross, then change the state from long to idle
      if (beam3Broken && beamFirst == 1 && ladderOn == 0) {
        beamFirst = 0;
        state = State::IDLE;
        previousMillis = currentMillis;
      }

      if (beam3Broken && beamFirst == 3 && ladderOn == 0) {
        beamFirst = 0;
        state = State::IDLE;
        previousMillis = currentMillis;
      }
      
      if (beam1Broken && beamFirst == 3 && ladderOn == 0) {
        beamFirst = 0;
        state = State::IDLE;
        previousMillis = currentMillis;
      }
      
      if (beam1Broken && beamFirst == 1 && ladderOn == 0) {
        beamFirst = 0;
        state = State::IDLE;
        previousMillis = currentMillis;
      }

      if (ladderOn == 0) {
        beamFirst = 0;
        state = State::IDLE;
        previousMillis = currentMillis;
      } 
      break;
  }
}


void capacitive_touch(Adafruit_MPR121 &cap, uint16_t &lasttouched) {
  currtouched = cap.touched();  // Create a variable currtouched1 that stores all touched rungs for board #1

  for (uint8_t i = 0; i < 12; i++) {
    // it if is touched and wasnt touched before, alert!
    if ((currtouched & _BV(i)) && !(lasttouched & _BV(i))) {
      Serial.print(i);
      Serial.println(" touched");
      digitalWrite(i + 22, HIGH);
    }
    // if it was touched and now isnt, alert!
    if (!(currtouched & _BV(i)) && (lasttouched & _BV(i))) {
      Serial.print(i);
      Serial.println(" released");
      digitalWrite(i + 22, LOW);
    }
  }

  // reset our state
  lasttouched = currtouched;


  // This portion of code creates a byte array with 10 columns, each of which corresponds to a rung
  // The array continually updates with a "1" in each column for a run that is touched, otherwise it's 0
  // The output is printed to Serial Monitor
  byte touchArray[rungNumber];
  for (int i = 0; i < rungNumber; i++) {  // Loop through the rungs to see which rungs are touched in each loop
    if (currtouched & (1 << i)) {
      touchArray[i] = 1;
    }
  }
  Serial.println();
  memset(touchArray, 0, rungNumber);

  // This portion of code creates an array that is used to get an integrated view
  // of when the mouse touched the ladder
  touchCountArray[arrayLength];
  int touchCount = 0;                 // Get the touch status as a 12-bit number
  for (uint8_t i = 0; i < 12; i++) {  // Loop through each touch pad to count the number of touches
    if (currtouched & (1 << i)) {
      touchCount++;
    }
  }
  touchCountArray[currentIndex] = touchCount;       // Store the touches in the array
  currentIndex = (currentIndex + 1) % arrayLength;  // Move to the next index, replace the previous
  //finding the sum of touchCountArray each cycle
  int sum = 0;
  for (int i = 0; i < arrayLength; i++) {
    sum += touchCountArray[i];
  }
  // Calculate the average
  float average = (float)sum / arrayLength;

  //defining ladderOn boolean
  if (average < 0.4) {
    ladderOn = false;
  } else if (average >= 0.4) {
    ladderOn = true;
  }
}

void light_assay() {
  photocellReading = analogRead(photocellPin);  
  // Light threshold is qualitatively determined
  if (photocellReading < 200) {
    lightsOn = false;
  } else {
    lightsOn = true;
  }
}