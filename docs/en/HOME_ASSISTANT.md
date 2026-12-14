# Home Assistant

Integration without ESPHome or MQTT: the ESP32 serves HTTP itself, so `rest` and `rest_command` are enough.
Examples are in the `home-assistant/` folder (replace `CLOCK_HOST` with the clock's address).

## Sensors

`home-assistant/clock.yaml`: three sensors (temperature, humidity, pressure) polled every 60 s. A sensor becomes
`unavailable` if the ESP32 has not seen the clock for over 3 min. HA converts the pressure itself; to see mmHg,
set the unit in the entity settings.

## Messages on the display

1. Add `rest_command.clock_message` (same file).
2. Add the script from `home-assistant/clock-script.yaml` to `scripts.yaml`. It is **queued** (`mode: queued`),
   at most three messages (extras are dropped), with a 30 s pause after each showing.
3. Call it from automations like this (see `clock-automation-example.yaml`):

```yaml
- action: script.turn_on          # exactly turn_on: the automation does not wait for the clock
  continue_on_error: true
  target: { entity_id: script.clock_notify }
  data:
    variables: { message: "Світла нема!", times: 3 }
```

Why `script.turn_on` and not calling the script directly: repeated messages last tens of seconds, and an
automation (for example one that shuts servers down when mains power is lost) must not wait for that.

Limits: text up to **40 characters**, no emoji, Cyrillic is supported; the message appears at the next
exchange (within the configured interval, by default ~1–5 s).

## Tips

* The readings change slowly; 60 s is enough and does not clutter the history.
* Message repeats: `times: 2`. Do not use many repeats on frequent events: the queue is limited anyway.
