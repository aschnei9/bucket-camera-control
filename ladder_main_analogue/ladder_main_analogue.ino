// Libraries
#include <Wire.h>
#include <math.h>
#include "Adafruit_MPR121.h"

#ifndef _BV
#define _BV(bit) (1 << (bit))
#endif

// Variables for Touch Strength Calculation
int touchStrengths[10]; // To hold absolute touch strength values
int pwmValues[10]; // To hold PWM values
uint16_t filteredDataArray[10]; // To hold filtered data values
uint16_t baselineDataArray[10]; // To hold baseline data values

// You can have up to 4 on one i2c bus but one is enough for testing!
Adafruit_MPR121 cap = Adafruit_MPR121();

// PWM Output Pins for Ladder Rungs
const int rungPins[10] = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11};

// Pin definitions
#define beam1PinVoltage 22
#define beam2PinVoltage 23
#define beam3PinVoltage 24
#define outputPinDay 25
#define outputPinNight 26
#define IDLE_PIN 28
#define SHORT_PIN 29
#define LONG_PIN 30

// defining variables
uint16_t lasttouched = 0; // variable for last capacitive touch sensor touched
uint16_t currtouched = 0; // variable for the capacitive touch sensor that is currently touched
int photocellPin = 8;     // Photocell analogue input on arduino, in this case using analog in 8
int photocellReading;     // Analog reading from resistor divider (arbitrary units)
int minimumBlinkInterval = 5000;   // minimum interval at which to blink (milliseconds)
int beamFirst = 0;                 // declare a variable that will track the first beam that is broken
const int rungNumber = 10;         // Number of rungs on the ladder
const int arrayLength = 500;        // Number of cycles that the array is able to store
int touchCountArray[arrayLength];  // creating array to store touch readings, initialized to all zeros
int currentIndex = 0;              // Index for the current reading stored in array
int touchMax = 250;                // variable that stores the maximum value for touch on that ladder. THIS MUST BE MEASURED MANUALLY
bool lightsOn = false;             // variable to indicate if the ambient room lights are on
bool ladderOn = false;             // if mouse is on the ladder
unsigned long currentMillis = 0;   //timestamp variable, will be a counter
unsigned long previousMillis = 0;
bool lightOutput = LOW;   // Declare your output variabe
// Define the states for the LED light in response to beam break

enum class State {
  IDLE,   //default condition, lights off
  SHORT,  //two endbeams are broken, light's turned on temporarily
  LONG,   //two endbeams and centerbeam are both broken, light's turned on for a prolonged period of time
};

// Declare the state variable
State state = State::IDLE;

void setup() {
  pinMode(beam1PinVoltage, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 22 is HIGH if circuit is switched off!
  pinMode(beam2PinVoltage, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 23 is HIGH if circuit is switched off!
  pinMode(beam3PinVoltage, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 24 is HIGH if circuit is switched off!
  Serial.begin(9600);                      // Init serial connection
  Serial.println("Basic MOSFET Driver Test");
  pinMode(outputPinDay, OUTPUT);
  pinMode(outputPinNight, OUTPUT);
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

  // Initialize PWM capable pins for ladder rungs
  for (int i = 0; i < 10; i++) {
    pinMode(rungPins[i], OUTPUT);
  }

  // Setup digital pins for beams and lights
  pinMode(beam1PinVoltage, INPUT_PULLUP);
  pinMode(beam2PinVoltage, INPUT_PULLUP);
  pinMode(beam3PinVoltage, INPUT_PULLUP);
  pinMode(outputPinDay, OUTPUT);
  pinMode(outputPinNight, OUTPUT);
  pinMode(IDLE_PIN, OUTPUT); // State indication pins
  pinMode(SHORT_PIN, OUTPUT);
  pinMode(LONG_PIN, OUTPUT);
}

void loop() {
  // Update the timestamp
  currentMillis = millis();  // Update the timestamp every millisecond

  // assay whether the ambient lights are on
  light_assay();

  //getting capacitive touch input
  capacitive_touch();

  // Update the light states
  updateStateMachine();

  // Set the light output
  if (lightsOn == true) {
  digitalWrite(outputPinDay, lightOutput);
  digitalWrite(outputPinNight, lightOutput);
  }

  else if (lightsOn == false) {
  digitalWrite(outputPinDay, LOW);
  digitalWrite(outputPinNight, lightOutput);
  }

    printArray("Filtered Data", filteredDataArray, 10);
    printArray("Baseline Data", baselineDataArray, 10);
    printArray("Touch Strengths", touchStrengths, 10);
    printArray("PWM Values", pwmValues, 10);

delay(1000);

} 

//code for switching between states
void updateStateMachine() {
  bool beam1Broken = digitalRead(beam1PinVoltage);  // read state of beam #1
  bool beam2Broken = digitalRead(beam2PinVoltage);  // read state of beam #2
  bool beam3Broken = digitalRead(beam3PinVoltage);  // read state of beam #3
  
  switch (state) {
    case State::IDLE: 
      digitalWrite(28, HIGH);
      digitalWrite(29, LOW);
      digitalWrite(30, LOW);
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
      digitalWrite(28, LOW);
      digitalWrite(29, HIGH);
      digitalWrite(30, LOW);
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
      digitalWrite(28, LOW);
      digitalWrite(29, LOW);
      digitalWrite(30, HIGH);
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


void capacitive_touch() {
  for (int i = 0; i < 10; i++) {
      filteredDataArray[i] = cap.filteredData(i);
      baselineDataArray[i] = cap.baselineData(i);
      touchStrengths[i] = abs((int)filteredDataArray[i] - (int)baselineDataArray[i]);

      pwmValues[i] = map(touchStrengths[i], 0, touchMax, 0, 255); // Adjust based on observed touch strength
      pwmValues[i] = constrain(pwmValues[i], 0, 255);
      analogWrite(rungPins[i], pwmValues[i]);
    }

  currtouched = cap.touched();  // Create a variable currtouched that stores all touched rungs

  for (uint8_t i = 0; i < 12; i++) {
    // it if is touched and wasnt touched before, alert!
    if ((currtouched & _BV(i)) && !(lasttouched & _BV(i))) {
      Serial.print(i);
      Serial.println(" touched");
    }
    // if it was touched and now isnt, alert!
    if (!(currtouched & _BV(i)) && (lasttouched & _BV(i))) {
      Serial.print(i);
      Serial.println(" released");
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

void printArray(const char* label, uint16_t array[], int length) {
  Serial.print(label); Serial.print(": ");
  for (int i = 0; i < length; i++) {
    Serial.print(array[i]);
    if (i < length - 1) Serial.print(", ");
  }
  Serial.println();
}

void printArray(const char* label, int array[], int length) {
  Serial.print(label); Serial.print(": ");
  for (int i = 0; i < length; i++) {
    Serial.print(array[i]);
    if (i < length - 1) Serial.print(", ");
  }
  Serial.println();
}
