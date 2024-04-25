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

// You can have up to 4 on one i2c bus but one is enough for testing!
Adafruit_MPR121 cap1 = Adafruit_MPR121();
Adafruit_MPR121 cap2 = Adafruit_MPR121();

// defining variables
uint16_t currtouched = 0; // variable for the capacitive touch sensor that is currently touched on board #1
int photocellPin = 8;     // Photocell analogue input on arduino, in this case using analog in 8
int photocellReading;     // Analog reading from resistor divider (arbitrary units)
int minimumBlinkInterval = 5000;   // (milliseconds) prevents fast switching between idle and short state after mice breaks the beam and before it touches any rungs
int beamFirst = 0;                 // declare a variable that will track the first beam that is broken
const int rungNumber = 10;         // Number of rungs on the ladder
const int arrayLength = 300;       // Number of cycles that the array is able to store
int touchCountArray[arrayLength];  // creating array to store touch readings, initialized to all zeros
int currentIndex = 0;              // Index for the current reading stored in array
bool ladderOn = false;             // if mouse is on the ladder
int outRungStatus[rungNumber];     // True or False for rung 1 to 10
int curRungStatus[rungNumber];
unsigned long currentMillis = 0;   //timestamp variable, will be a counter in milliseconds
unsigned long previousMillis = 0;  // stores the last time the milli counter was updated
unsigned long currentMicros = 0;   //timestamp variable, will be a counter in microseconds
unsigned long previousMicros = 0;  // Stores the last time the variable was updated
const long interval = 500;         // Interval at which to update the variable (500 microseconds, or 0.5 millisecond
bool ladderChoice;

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

  digitalWrite(outputPinNight, HIGH); // Sets IR lights to be on all the time
}

void loop() {
  currentMillis = millis();  // Update the timestamp every millisecond
  currentMicros = micros();  // Update the timestamp every microsecond

  if (currentMicros - previousMicros >= interval) {
    previousMicros = currentMicros; // Remember the time of this update
    ladderChoice = !ladderChoice;
  }
  digitalWrite(32, ladderChoice);

  if (ladderChoice == HIGH) {   //getting capacitive touch input for the board that has been selected for this cycle
    capacitive_touch(cap1);
  } else {
    capacitive_touch(cap2);
  }
  // Update the light states
  updateStateMachine();
}

void switchToIdle() {
  digitalWrite(outputPinDay, LOW);
  state = State::IDLE;
  digitalWrite(33, HIGH);
  digitalWrite(34, LOW);
  digitalWrite(35, LOW);
}

void switchToShort() {
  if (is_light_on()) {
    digitalWrite(outputPinDay, HIGH);
  }
  else {
    digitalWrite(outputPinDay, LOW);
  }
  state = State::SHORT;
  digitalWrite(33, LOW);
  digitalWrite(34, HIGH);
  digitalWrite(35, LOW);
}

void switchToLong() {
  if (is_light_on()) {
    digitalWrite(outputPinDay, HIGH);
  }
  else {
    digitalWrite(outputPinDay, LOW);
  }
  state = State::LONG;
  digitalWrite(33, LOW);
  digitalWrite(34, LOW);
  digitalWrite(35, HIGH);
}


//code for switching between states
void updateStateMachine() {
  bool beam1Broken = digitalRead(beam1PinVoltage);  // read state of beam #1
  bool beam2Broken = digitalRead(beam2PinVoltage);  // read state of beam #2
  bool beam3Broken = digitalRead(beam3PinVoltage);  // read state of beam #3
  
  switch (state) {
    case State::IDLE:
      // If the endbeam or centerbeam switch their logic, then change the state from idle to short
      if (beam1Broken && ladderOn == 0) {
        beamFirst = 1;
        previousMillis = currentMillis;
        switchToShort();
      }
      
      if (beam3Broken && ladderOn == 0) {
        beamFirst = 3;
        previousMillis = currentMillis;
        switchToShort();
      }
      break;

    case State::SHORT:
      // If the timestamp becomes greater than time 1, return to idle
      if (currentMillis - previousMillis >= minimumBlinkInterval && ladderOn == 0) {
        switchToIdle();
      }

      // If centerbeam switch its logic and either of the start beams was already triggered
      if (beam2Broken && (beamFirst == 1 || beamFirst == 3)) {
        previousMillis = currentMillis;
        switchToLong();
      }
      break;

    case State::LONG:
      if (ladderOn == 0) {
        beamFirst = 0;
        previousMillis = currentMillis;
        switchToIdle();
      } 
      break;
  }
}

void intToBitArray(int num, int* bitArray, int size) {
  for (int i = 0; i < size; i++) {
    bitArray[i] = (num >> i) & 1;
  }
}

void capacitive_touch(Adafruit_MPR121 &cap) {
  currtouched = cap.touched();  // Create a variable currtouched1 that stores all touched rungs for board #1 as a sum of binary outputs
  intToBitArray(currtouched, curRungStatus, rungNumber); // return a 1/0 array of size 10; [1,0,0,0,1,0,0,0,0] means rung 1 and 6 were touched
  for (int i = 0; i < rungNumber; i++) {
    // Only invoke a digitalWrite when there are changes (when the array outRungStatus is different from the array curRungStatus).
    if (outRungStatus[i] != curRungStatus[i]) {
      outRungStatus[i] = curRungStatus[i];
      digitalWrite(i + 22, outRungStatus[i]);
    }
  }

  int anyTouch = (currtouched > 0) ? 1 : 0;
  if (currentIndex < arrayLength) {
    touchCountArray[currentIndex++] = anyTouch;  // Store the number and move curr pointer
  } else {
    touchCountArray[0] = anyTouch;
    currentIndex = 0;
  }

  //finding the average of touchCountArray each cycle
  int sum = 0;
  for (int i = 0; i < arrayLength; i++) {
    sum += touchCountArray[i];
  }
  float average = (float)sum / arrayLength;

  //defining ladderOn boolean
  if (average < 0.3) {
    ladderOn = false;
  } else {
    ladderOn = true;
  }
}

bool is_light_on() {
  if (analogRead(photocellPin) < 300) {
    return false;
  } else {
    return true;
  }
}
