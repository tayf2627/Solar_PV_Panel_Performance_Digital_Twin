"""Replay a measurement CSV over MQTT, exactly as the ESP32 will publish.

When the hardware is ready, this script is replaced by the ESP32 firmware;
nothing else in the pipeline changes.

Usage:
    python -m solar_pv_digital_twin.mqtt_publisher --csv data/shading_day.csv --speed 300
"""

import argparse

import paho.mqtt.client as mqtt

from . import config
from .sources import read_csv, replay, shift_to_date


def publish_csv(csv_path, host=config.MQTT_HOST, port=config.MQTT_PORT,
                panel_id=config.PANEL_ID, speed=0.0, interval_s=None, today=False):
    topic = config.TOPIC_TELEMETRY.format(panel_id=panel_id)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"pv-csv-replay-{panel_id}")
    client.connect(host, port)
    client.loop_start()

    count = 0
    try:
        source = read_csv(csv_path)
        if today:
            source = shift_to_date(source)
        for m in replay(source, speed=speed, interval_s=interval_s):
            info = client.publish(topic, m.to_json(), qos=1)
            info.wait_for_publish()
            count += 1
            print(f"[pub] {topic} {m.ts:%H:%M} V={m.v:.2f} I={m.i:.3f}")
    finally:
        client.loop_stop()
        client.disconnect()

    print(f"Published {count} measurements to {topic}")
    return count


def main():
    parser = argparse.ArgumentParser(description="Replay a CSV file to MQTT")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--host", default=config.MQTT_HOST)
    parser.add_argument("--port", type=int, default=config.MQTT_PORT)
    parser.add_argument("--panel-id", default=config.PANEL_ID)
    parser.add_argument("--speed", type=float, default=0.0,
                        help="time acceleration (300 = 5 min of data per second, 0 = no delay)")
    parser.add_argument("--interval", type=float, default=None,
                        help="fixed seconds between messages (overrides --speed)")
    parser.add_argument("--today", action="store_true",
                        help="shift the recorded day(s) to start today (for the dashboard)")
    args = parser.parse_args()
    publish_csv(args.csv, args.host, args.port, args.panel_id, args.speed, args.interval, args.today)


if __name__ == "__main__":
    main()
