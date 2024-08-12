// Define the pins
const int IDLE = 33;
const int SHORT = 34;
const int LONG = 35;

void setup() {
    // Initialize the digital pins as outputs
    pinMode(IDLE, OUTPUT);
    pinMode(SHORT, OUTPUT);
    pinMode(LONG, OUTPUT);
}

void loop() {
    digitalWrite(IDLE, LOW);
    digitalWrite(SHORT, HIGH);
    delay(1000);
    digitalWrite(SHORT, LOW);
    digitalWrite(LONG, HIGH);
    delay(1000);
    digitalWrite(LONG, LOW);
    digitalWrite(IDLE, HIGH);
    delay(1000);
}

