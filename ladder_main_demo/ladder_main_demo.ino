// this is lisa's comment
// Libraries
#include <Wire.h>
#include <math.h>
#include "Adafruit_MPR121.h"

// Pin definitions
#define beam1PinVoltage 5   // Digital pin 5 is wired to Optocoupler #1 (Beam break #1)
#define beam2PinVoltage 7   // Digital pin 7 is wired to Optocoupler #2 (Beam break #2)
#define beam3PinVoltage 9   // Digital pin 9 is wired to Optocoupler #3 (Beam break #3)
#define outputPinVoltage 3  //Digital pin 3 is wired to solid-state relay, which sends 5V when Mode = HIGH
// #define rung1 22
// #define rung2 23
// #define rung3 24
// #define rung4 25
// #define rung5 26
// #define rung6 27
// #define rung7 28
// #define rung8 29
// #define rung9 30
// #define rung10 31
#define trialBNC 32
#ifndef _BV
#define _BV(bit) (1 << (bit))
#endif

// You can have up to 4 on one i2c bus but one is enough for testing!
Adafruit_MPR121 cap = Adafruit_MPR121();

// Keeps track of the last pins touched
// so we know when buttons are 'released'
uint16_t lasttouched = 0;
uint16_t currtouched = 0;

// defining variables
int minimumBlinkInterval = 2000;   // minimum interval at which to blink (milliseconds)
int maximumBlinkInterval = 10000;  // maximum interval at which to blink if the center beam is hit
const int rungNumber = 10;         // Number of rungs on the ladder
const int arrayLength = 50;        // Number of cycles that the array is able to store
int touchCountArray[arrayLength];  // creating array to store touch readings, initialized to all zeros
int currentIndex = 0;              // Index for the current reading stored in array
bool ladderON = false;             // if mouse is on the ladder
unsigned long currentMillis = 0;   //timestamp variable, will be a counter
unsigned long previousMillis = 0;
bool lightOutput = LOW;   // Declare your output variabe
int pulseDuration = 200;  // Pulse duration in milliseconds
int numPulses = 0;
int pulseCount = 0;
unsigned long prevMillis = 0;
// Define the states for the LED light in response to beam break
enum class State {
  IDLE,   //default condition, light's off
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
  Serial.println("Basic MOSFET Driver Test");
  pinMode(outputPinVoltage, OUTPUT);
  while (!Serial) {  // needed to keep leonardo/micro from starting too fast!
    delay(10);
  }

  Serial.println("Adafruit MPR121 Capacitive Touch sensor test");
  // Default address is 0x5A, if tied to 3.3V its 0x5B
  // If tied to SDA its 0x5C and if SCL then 0x5D
  if (!cap.begin(0x5A)) {
    Serial.println("MPR121 not found, check wiring?");
    while (1)
      ;
  }
  Serial.println("MPR121 found!");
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

  pinMode(32, OUTPUT);  //output for IDLE state
  pinMode(33, OUTPUT);  //output for SHORT
  pinMode(34, OUTPUT);  //output for LONG
}

void loop() {
  // Update the timestamp
  currentMillis = millis();  // Update the timestamp every millisecond

  //getting capacitive touch input
  capacitive_touch();

  // Update the light states
  updateStateMachine();

  // Set the light output
  digitalWrite(outputPinVoltage, lightOutput);

  // put a delay so it isn't overwhelming
  // delay(10);
}


// Start lights or stop lights
// arguments lonoff bool
// Const IP, PORT
// Channel number
// String can be tricky how to decode encode
void turn_on_off_lights()
{
  //
};   

//code for switching between states
void updateStateMachine() {
  bool beam1Broken = digitalRead(beam1PinVoltage);  // read state of beam #1
  bool beam2Broken = digitalRead(beam2PinVoltage);  // read state of beam #2
  bool beam3Broken = digitalRead(beam3PinVoltage);  // read state of beam #3
  switch (state) {
    case State::IDLE:
        // Start lights or stop lights
      turn_on_off_lights();   
      digitalWrite(32, HIGH);
      digitalWrite(33, LOW);
      digitalWrite(34, LOW);
      // Comment in if continuous light, comment out if you want light pulses
      lightOutput = LOW;
      // Comment in if light pulses, comment out if you want continuous light
      // numPulses = 1;
      // if (currentMillis - prevMillis >= pulseDuration) {
      //   prevMillis = currentMillis;
      //   if (pulseCount < numPulses * 2) {
      //     lightOutput = !lightOutput;
      //   }
      //   pulseCount++;
      //   if (pulseCount >= numPulses * 2) {
      //     lightOutput = LOW;
      //     // Finish the pulses
      //     // Additional actions can be performed here after the pulses
      //   }
      // }
      // If the endbeam or centerbeam switch their logic, then change the state from idle to short
      if ((beam1Broken && ladderON == 0) || (beam3Broken && ladderON == 0)) {
        state = State::SHORT;
        previousMillis = currentMillis;
        pulseCount = 0;
      }
      break;

    case State::SHORT:
      // Start lights or stop lights
      turn_on_off_lights();
      // Comment in if continuous light, comment out if you want light pulses
      lightOutput = HIGH;
      // Comment in if light pulses, comment out if you want continuous light   
      // numPulses = 5;
      // digitalWrite(32, LOW);
      // digitalWrite(33, HIGH);
      // digitalWrite(34, LOW);
      // if (currentMillis - prevMillis >= pulseDuration) {
      //   prevMillis = currentMillis;
      //   if (pulseCount < numPulses * 2) {
      //     lightOutput = !lightOutput;
      //   }
      //   pulseCount++;
      //   if (pulseCount >= numPulses * 2) {
      //     lightOutput = LOW;
      // // Finish the pulses
      // // Additional actions can be performed here after the pulses
      //   }
      // }
      // If the timestamp becomes greater than time 1, return to idle
      if (currentMillis - previousMillis >= minimumBlinkInterval) {
        state = State::IDLE;
        pulseCount = 0;
      }
      // If centerbeam switch its logic and timestamp is less than time 2, switch to LONG
      else if (beam2Broken && currentMillis - previousMillis < maximumBlinkInterval) {
        state = State::LONG;
        //lightOutput = LOW;
        pulseCount = 0;
      }
      break;

    case State::LONG:
      // Start lights or stop lights
      turn_on_off_lights();    
      digitalWrite(32, LOW);
      digitalWrite(33, LOW);
      digitalWrite(34, HIGH);
      // Comment in if continuous light, comment out if you want light pulses
      // lightOutput = HIGH;
      // Comment in if light pulses, comment out if you want continuous light  
      // numPulses = 9;
      // if (currentMillis - prevMillis >= pulseDuration) {
      //   prevMillis = currentMillis;
      //   if (pulseCount < (numPulses * 2)-1 ) {
      //     lightOutput = !lightOutput;
      //   }
      //   pulseCount++;
      //   if (pulseCount > (numPulses * 2) -1) {
      //     lightOutput = LOW;
      //   }
      // }
      // If the endbeam or centerbeam switch their logic, then change the state from long to idle
      if (currentMillis - previousMillis > maximumBlinkInterval) {
        state = State::IDLE;
        pulseCount = 0;
      }
      break;
  }
}


void capacitive_touch() {
  currtouched = cap.touched();  // Create a variable currtouched that stores all touched rungs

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
  // The output is printexd to Serial Monitor
  byte touchArray[rungNumber];
  for (int i = 0; i < rungNumber; i++) {  // Loop through the rungs to see which rungs are touched in each loop
    if (currtouched & (1 << i)) {
      touchArray[i] = 1;
    }
    Serial.print(touchArray[i]);
    Serial.print(", ");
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

  //defining ladderON boolean
  if (average < 0.4) {
    ladderON = false;
  } else if (average >= 0.4) {
    ladderON = true;
  }
}
