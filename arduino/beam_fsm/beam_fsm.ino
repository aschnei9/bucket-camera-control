// Libraries

#include <Wire.h>
#include "Adafruit_MPR121.h"

// Pin definitions

#define PIN_VOLTAGE_READ_A 5  // Digital pin 5 is wired to Optocoupler #1 (Beam break #1)
#define PIN_VOLTAGE_READ_B 7  // Digital pin 7 is wired to Optocoupler #2 (Beam break #2)
#define PIN_VOLTAGE_READ_C 9  // Digital pin 9 is wired to Optocoupler #3 (Beam break #3)
#define driverPin 3


#ifndef _BV
#define _BV(bit) (1 << (bit))
#endif

// You can have up to 4 on one i2c bus but one is enough for testing!
Adafruit_MPR121 cap = Adafruit_MPR121();

// Keeps track of the last pins touched
// so we know when buttons are 'released'
uint16_t lasttouched = 0;
uint16_t currtouched = 0;

// constants won't change:
int time_short = 10000;  // minimum interval at which to blink (milliseconds)
int time_long = 20000; // define the length of time that the lights will remain on if the center beam is hit
int test = 0;

// Define the states
enum class State {
  IDLE,
  SHORT,
  LONG,
};

// Define the inputs
enum class Input {
  TIME1,
  TIME2,
  ENDBEAM,
  CENTERBEAM,
  LADDER,
};

// Declare the state variable
State state = State::IDLE;

// Declare the timestamp variable
// Generally, you should use "unsigned long" for variables that hold time
unsigned long currentMillis = 0;  // will be a counter
unsigned long previousMillis = 0;

// Define your inputs
int time1 = time_short;
int time2 = time_long;

// Declare your output variabe
bool lightOutput = false;

void setup() {
  pinMode(PIN_VOLTAGE_READ_A, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 5 is HIGH if circuit is switched off!
  pinMode(PIN_VOLTAGE_READ_B, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 7 is HIGH if circuit is switched off!
  pinMode(PIN_VOLTAGE_READ_C, INPUT_PULLUP);  // Input pullup means that the signal for digital pin 9 is HIGH if circuit is switched off!
  Serial.begin(9600);                       // Init serial connection
  Serial.println("Basic MOSFET Driver Test");
  pinMode(driverPin, OUTPUT);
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
  pinMode(22, OUTPUT);
  pinMode(23, OUTPUT);
  pinMode(24, OUTPUT);
  pinMode(25, OUTPUT);
  pinMode(26, OUTPUT);
  pinMode(27, OUTPUT);
  pinMode(28, OUTPUT);
  pinMode(29, OUTPUT);
  pinMode(30, OUTPUT);
  pinMode(31, OUTPUT);
}

void loop() {
// Read the input pins
  // state_a = digitalRead(PIN_VOLTAGE_READ_A);  // read state of circuit #1
  // state_b = digitalRead(PIN_VOLTAGE_READ_B);  // read state of circuit #2
  // state_c = digitalRead(PIN_VOLTAGE_READ_C);  // read state of circuit #3

  // Update the timestamp
  currentMillis = millis(); // Update the timestamp every millisecond

  // Update the state machine
  updateStateMachine();

  // Set the light output
  digitalWrite(driverPin, lightOutput);

   // Get the currently touched pads
  currtouched = cap.touched();

  for (uint8_t i = 0; i < 12; i++) {
    // it if *is* touched and *wasnt* touched before, alert!
    if ((currtouched & _BV(i)) && !(lasttouched & _BV(i))) {
      Serial.print(i);
      Serial.println(" touched");
      digitalWrite(i + 22, HIGH);
    }
    // if it *was* touched and now *isnt*, alert!
    if (!(currtouched & _BV(i)) && (lasttouched & _BV(i))) {
      Serial.print(i);
      Serial.println(" released");
      digitalWrite(i + 22, LOW);
    }
  }

  //testing plot for single channel
  if ((currtouched & _BV(0))) {
    test = 1;
  }
  if (!(currtouched & _BV(0))) {
    test = 0;
  }
    Serial.print("Baseline:");
    Serial.print(0);
    Serial.print(",");
    Serial.print("Rung1:");
    Serial.println(test);
  //end plot test

  // reset our the capactive touch sensor state
  lasttouched = currtouched;

  // comment out this line for detailed data from the sensor!
  return;

  // debugging info, what
  Serial.print("\t\t\t\t\t\t\t\t\t\t\t\t\t 0x");
  Serial.println(cap.touched(), HEX);
  Serial.print("Filt: ");
  for (uint8_t i = 0; i < 12; i++) {
    Serial.print(cap.filteredData(i));
    Serial.print("\t");
  }
  Serial.println();
  Serial.print("Base: ");
  for (uint8_t i = 0; i < 12; i++) {
    Serial.print(cap.baselineData(i));
    Serial.print("\t");
  }
  Serial.println();

  // put a delay so it isn't overwhelming
  delay(100);
  
}

void updateStateMachine() {
  bool state_a = digitalRead(PIN_VOLTAGE_READ_A);  // read state of circuit #1
  bool state_b = digitalRead(PIN_VOLTAGE_READ_B);  // read state of circuit #2
  bool state_c = digitalRead(PIN_VOLTAGE_READ_C);  // read state of circuit #3
  switch (state) {
    case State::IDLE:
      // If the endbeam or centerbeam switch their logic, then change the state from idle to short
      if (state_a || state_b || state_c) {
        state = State::SHORT;
        previousMillis = currentMillis;
        lightOutput = HIGH;
      }
      break;
    case State::SHORT:
      // If the timestamp becomes greater than time 1, return to idle
      if (currentMillis - previousMillis >= time1) {
        state = State::IDLE;
        lightOutput = LOW;
      }
      break;
    case State::LONG:
      // If the endbeam or centerbeam switch their logic, then change the state from long to idle
      if (currentMillis > time2) {
        state = State::IDLE;
        lightOutput = LOW;
      }
      break;
  }
}
