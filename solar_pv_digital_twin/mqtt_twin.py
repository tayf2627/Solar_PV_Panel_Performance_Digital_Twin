"""Twin engine service over MQTT.

Subscribes : pv/+/telemetry         raw measurements (ESP32 or CSV replay)
Publishes  : pv/<id>/twin           model output + status for every sample
             pv/<id>/alarm          only when the status changes (retained)
             pv/<id>/daily          running daily energy / PR (retained)
             pv/<id>/daily/closed   final summary of the previous day (retained)

Every twin result is also appended to output/live/<id>_twin_log.csv.

Usage:
    python -m solar_pv_digital_twin.mqtt_twin
"""

import argparse
import csv
import json
from pathlib import Path

import paho.mqtt.client as mqtt

from . import config
from .contract import Measurement
from .engine import TwinEngine

LOG_FIELDS = [
    "ts", "v", "i", "p_measured_w", "irradiance_w_m2", "t_back_c", "t_cell_c",
    "p_expected_w", "p_mpp_w", "v_mp", "i_mp", "deviation_pct",
    "deviation_avg_pct", "status", "fault_type",
]


class TwinService:

    def __init__(self, log_dir="output/live"):
        self.engines = {}
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def engine_for(self, panel_id):
        if panel_id not in self.engines:
            self.engines[panel_id] = TwinEngine()
        return self.engines[panel_id]

    def handle(self, topic, payload):
        """Process one telemetry message. Returns [(topic, payload, retain)]."""
        panel_id = topic.split("/")[1]
        try:
            m = Measurement.from_json(payload)
        except (ValueError, TypeError) as exc:
            print(f"[twin] bad payload on {topic}: {exc}")
            return []

        engine = self.engine_for(panel_id)
        result = engine.process(m)
        self._log(panel_id, result)

        # Explicit "NONE" so dashboards do not keep showing the last fault type
        result = dict(result, fault_type=result["fault_type"] or "NONE")
        out = [(config.TOPIC_TWIN.format(panel_id=panel_id), result, False)]
        if result["status_changed"]:
            alarm = {k: result[k] for k in ("ts", "ts_unix_ms", "status", "fault_type",
                                            "deviation_avg_pct")}
            out.append((config.TOPIC_ALARM.format(panel_id=panel_id), alarm, True))
        if "day_closed" in result:
            out.append((config.TOPIC_DAILY.format(panel_id=panel_id) + "/closed",
                        result["day_closed"], True))
        out.append((config.TOPIC_DAILY.format(panel_id=panel_id), engine.daily_summary(), True))

        print(f"[twin] {panel_id} {m.ts:%H:%M} P={result['p_measured_w']:.1f}W "
              f"exp={result['p_expected_w']:.1f}W dev={result['deviation_avg_pct']} "
              f"{result['status']}")
        return [(t, json.dumps({k: v for k, v in p.items() if k != "day_closed"}), r)
                for t, p, r in out]

    def _log(self, panel_id, result):
        path = self.log_dir / f"{panel_id}_twin_log.csv"
        new = not path.exists()
        with path.open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_FIELDS, extrasaction="ignore")
            if new:
                writer.writeheader()
            writer.writerow(result)


def run(host=config.MQTT_HOST, port=config.MQTT_PORT, log_dir="output/live"):
    service = TwinService(log_dir)
    telemetry = config.TOPIC_TELEMETRY.format(panel_id="+")

    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"[twin] connected to {host}:{port} ({reason_code}), subscribing {telemetry}")
        client.subscribe(telemetry, qos=1)

    def on_message(client, userdata, msg):
        for topic, payload, retain in service.handle(msg.topic, msg.payload):
            client.publish(topic, payload, qos=1, retain=retain)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pv-twin-engine")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(host, port)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("\n[twin] stopped")
    finally:
        client.disconnect()


def main():
    parser = argparse.ArgumentParser(description="Run the twin engine as an MQTT service")
    parser.add_argument("--host", default=config.MQTT_HOST)
    parser.add_argument("--port", type=int, default=config.MQTT_PORT)
    parser.add_argument("--log-dir", default="output/live")
    args = parser.parse_args()
    run(args.host, args.port, args.log_dir)


if __name__ == "__main__":
    main()
