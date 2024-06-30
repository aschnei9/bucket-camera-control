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
int beamFirst = 0;                 // declare a variable that will track the first beam that is broken
const int rungNumber = 10;         // Number of rungs on the ladder
const int arrayLength = 50;       // Number of cycles that the array is able to store
int touchCountArray[arrayLength];  // creating array to store touch readings, initialized to all zeros
int currentIndex = 0;              // Index for the current reading stored in array
bool ladderOn = false;             // if mouse is on the ladder
int outRungStatus1[rungNumber];     // True or False for rung 1 to 10
int curRungStatus1[rungNumber];
int outRungStatus2[rungNumber];     // True or False for rung 1 to 10
int curRungStatus2[rungNumber];
const long interval = 500;         // (microseconds) Interval at which to update which side of the ladder is being recorded
const long minimumBlinkInterval = 5000000;   // (microseconds) prevents fast switching between idle and short state after mice breaks the beam and before it touches any rungs
unsigned long currentMicros = 0;   // timestamp variable, will be a counter in microseconds
unsigned long previousMicros = 0;  // Stores the last time the variable was updated
unsigned long lastShortMicros = 0; // Used with minimumBlinkIntervial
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
  
  Wire.begin();
  Wire.setClock(800000UL);
  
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

  // 0x5A ladder rung pin assigments
  pinMode(22, OUTPUT);  //0x5A rung 0
  pinMode(23, OUTPUT);  //0x5A rung 1
  pinMode(24, OUTPUT);  //0x5A rung 2
  pinMode(25, OUTPUT);  //0x5A rung 3
  pinMode(26, OUTPUT);  //0x5A rung 4
  pinMode(27, OUTPUT);  //0x5A rung 5
  pinMode(28, OUTPUT);  //0x5A rung 6
  pinMode(29, OUTPUT);  //0x5A rung 7
  pinMode(30, OUTPUT);  //0x5A rung 8
  pinMode(31, OUTPUT);  //0x5A rung 9

  // 0x5B ladder rung pin assigments
  pinMode(32, OUTPUT);  //0x5B rung 0
  pinMode(33, OUTPUT);  //0x5A rung 1
  pinMode(34, OUTPUT);  //0x5A rung 2
  pinMode(35, OUTPUT);  //0x5A rung 3
  pinMode(36, OUTPUT);  //0x5A rung 4
  pinMode(37, OUTPUT);  //0x5A rung 5
  pinMode(38, OUTPUT);  //0x5A rung 6
  pinMode(39, OUTPUT);  //0x5A rung 7
  pinMode(40, OUTPUT);  //0x5A rung 8
  pinMode(41, OUTPUT);  //0x5A rung 9

  // Beam break pin assignments
  pinMode(42, OUTPUT);  //output for IDLE state
  pinMode(43, OUTPUT);  //output for SHORT
  pinMode(44, OUTPUT);  //output for LONG

  digitalWrite(outputPinNight, HIGH); // Sets IR lights to be on all the time
  switchToIdle();
}

void loop() {
  currentMicros = micros();
  capacitive_touch(cap1, 22, curRungStatus1, outRungStatus1);  // For board 1
  capacitive_touch(cap2, 32, curRungStatus2, outRungStatus2);  // For board 2

  // Update the light states
  updateStateMachine();
}

void switchToIdle() {
  digitalWrite(outputPinDay, LOW);
  state = State::IDLE;
  digitalWrite(42, HIGH);
  digitalWrite(43, LOW);
  digitalWrite(44, LOW);
}

void switchToShort() {
  // Serial.println("switching to short");
  if (is_light_on()) {
    digitalWrite(outputPinDay, HIGH);
  }
  else {
    digitalWrite(outputPinDay, LOW);
  }
  state = State::SHORT;
  digitalWrite(42, LOW);
  digitalWrite(43, HIGH);
  digitalWrite(44, LOW);
  lastShortMicros = currentMicros;
}

void switchToLong() {
  if (is_light_on()) {
    digitalWrite(outputPinDay, HIGH);
  }
  else {
    digitalWrite(outputPinDay, LOW);
  }
  state = State::LONG;
  digitalWrite(42, LOW);
  digitalWrite(43, LOW);
  digitalWrite(44, HIGH);
  lastShortMicros = currentMicros;
}

//code for switching between states
void updateStateMachine() {
  bool beam1Broken = digitalRead(beam1PinVoltage);  // read state of beam #1
  bool beam2Broken = digitalRead(beam2PinVoltage);  // read state of beam #2
  bool beam3Broken = digitalRead(beam3PinVoltage);  // read state of beam #3

  switch (state) {
    case State::IDLE:
      if ((beam1Broken || beam3Broken) && ladderOn == 0) {
        switchToShort();
      }
      break;

    case State::SHORT:
      if ((currentMicros - lastShortMicros >= minimumBlinkInterval) && ladderOn == 0) {
        switchToIdle();
      }
      if (beam2Broken) {
        switchToLong();
      }
      break;

    case State::LONG:
      if ((currentMicros - lastShortMicros >= minimumBlinkInterval) && ladderOn == 0) {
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

void capacitive_touch(Adafruit_MPR121 &cap, int offset, int* curRungStatus, int* outRungStatus) {
  uint16_t currtouched = cap.touched();  // Store touched rungs as a sum of binary outputs
  intToBitArray(currtouched, curRungStatus, rungNumber); // Return a 1/0 array of size 10

  for (int i = 0; i < rungNumber; i++) {
    // Only invoke a digitalWrite when there are changes (when the array outRungStatus is different from the array curRungStatus).
    if (outRungStatus[i] != curRungStatus[i]) {
      outRungStatus[i] = curRungStatus[i];
      digitalWrite(i + offset, outRungStatus[i]);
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
  if (average < 0.1) { // the threhold must be greater than 0.5, because of ladder has 2 sides
    ladderOn = false;
  } else {
    ladderOn = true;
  }
}

bool is_light_on() {
  if (analogRead(photocellPin) < 300) {
    // Serial.println("it's night");
    return false;
  } else {
    // Serial.println("it's day");
    return true;
  }
}
