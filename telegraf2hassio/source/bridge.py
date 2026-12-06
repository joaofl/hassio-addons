"""Translate Telegraf JSON metrics into Home Assistant MQTT discovery sensors."""

import hashlib
import json
import logging
import time

VERSION = "0.1"
HA_PREFIX = "homeassistant/sensor"
STATE_PREFIX = "telegraf2ha"

# Tags appended to the metric name, so that e.g. two disks become two sensors
ID_TAGS = ("device", "interface", "feature")

log = logging.getLogger(__name__)


def cleanout_string(string):
    return string.replace("-", "_").replace("/", "_")


class RateCalculator:
    """Rate of change of one field between two consecutive metrics."""

    def __init__(self):
        self._prev_value = 0
        self._prev_t = 0.0

    def rate(self, value, t):
        delta = value - self._prev_value
        rate = float(delta) / (t - self._prev_t)

        self._prev_value = value
        self._prev_t = t

        # First time being called: no previous known value
        if value == delta:
            rate = 0.0

        return rate


class telegraf_mqtt_bridge:
    def __init__(self, transmit_callback, calc_rate=""):
        self.transmit = transmit_callback
        # calc_rate is a comma separated list of measurement UIDs
        self.rates = {uid: RateCalculator() for uid in calc_rate.split(",") if uid}
        # unique_id -> (discovery topic, discovery payload)
        self.announced = {}

    def handle(self, topic, payload):
        """Process one MQTT message from Telegraf. Bad messages are logged and skipped."""
        try:
            data = json.loads(payload)
        except ValueError as err:
            log.warning(f"Ignoring non-JSON message on {topic}: {err}")
            return

        # With batching enabled, Telegraf's JSON serializer wraps the metrics
        # in {"metrics": [...]}
        if isinstance(data, dict) and isinstance(data.get("metrics"), list):
            metrics = data["metrics"]
        else:
            metrics = [data]

        for metric in metrics:
            try:
                self._handle_metric(topic, metric)
            except Exception:
                log.exception(f"Failed to process metric on {topic}: {str(metric)[:300]}")

    def announce_all(self):
        """Publish again every discovery config, e.g. after Home Assistant restarted."""
        for topic, config in self.announced.values():
            self.transmit(topic, json.dumps(config), retain=True)

    def _handle_metric(self, topic, metric):
        if not (isinstance(metric, dict)
                and isinstance(metric.get("name"), str)
                and isinstance(metric.get("fields"), dict) and metric["fields"]
                and isinstance(metric.get("tags", {}), dict)):
            log.warning(f"Ignoring message on {topic} that is not a Telegraf JSON metric: {str(metric)[:300]}")
            return

        metric.setdefault("tags", {})
        # Telegraf omits the host tag with omit_hostname = true. Its default
        # MQTT topic is <prefix>/<host>/<plugin>, so fall back to that.
        host = metric["tags"].get("host")
        if not host:
            levels = topic.split("/")
            host = levels[-2] if len(levels) >= 3 else "telegraf"

        base_name, sensor = self._sensor_name(metric)
        fields = self._add_rates(host, sensor, metric["fields"], metric.get("timestamp") or time.time())

        new = [self._announce(host, sensor, base_name, field, value) for field, value in fields.items()]

        self.transmit(f"{STATE_PREFIX}/{host}/{sensor}/data", json.dumps(fields))

        if any(new):
            log.info(f"Added sensor: {STATE_PREFIX}/{host}/{sensor}/[{','.join(fields)}]")

    @staticmethod
    def _sensor_name(metric):
        """Return (name without uid suffix, full sensor name)."""
        tags = metric["tags"]
        name = metric["name"]

        # Use tag values to differentiate measurements with same name
        if len(tags) > 1:
            for tag in ID_TAGS:
                name += ("_" + tags.get(tag, "")).rstrip("_")

        # Append a suffix derived from the field names, to differ metrics with the
        # same name but different fields (e.g. the several "system" metrics).
        # Note: hashes the str() of dict_keys; keep it so existing names stay stable.
        uid = hashlib.sha1(str(metric["fields"].keys()).encode()).hexdigest()[0:2]

        base_name = cleanout_string(name)
        return base_name, f"{base_name}_{uid}"

    def _add_rates(self, host, sensor, fields, t):
        """Return the fields, plus a <field>_dt rate for the ones listed in calc_rate."""
        if not self.rates:
            return fields

        fields = dict(fields)
        for field, value in list(fields.items()):
            calc = self.rates.get(cleanout_string(f"{host}_{sensor}_{field}"))
            if calc is not None:
                fields[f"{field}_dt"] = calc.rate(value, t)
        return fields

    def _announce(self, host, sensor, base_name, field, value):
        """Publish the discovery config of a field the first time it is seen."""
        unique_id = f"{host}_{sensor}_{field}"
        if unique_id in self.announced:
            return False

        config = {
            "name": f"{host}_{base_name}_{field}",
            "state_topic": f"{STATE_PREFIX}/{host}/{sensor}/data",
            "device": {
                "identifiers": "bridge",
                "model": "your_bridge",
                "name": host,
                "sw_version": VERSION,
                "manufacturer": "telegraf2ha",
            },
            "unique_id": unique_id,
            "platform": "mqtt",
        }

        # Telegraf fields can be numbers, booleans or strings (e.g. inputs.system "os").
        # Only numeric fields can be rounded and carry a unit of measurement.
        if isinstance(value, (int, float)):
            config["unit_of_measurement"] = ""
            config["value_template"] = f"{{{{ value_json.{field} | round(2) }}}}"
        else:
            # Text sensor: no unit, otherwise HA expects a numeric state
            config["value_template"] = f"{{{{ value_json.{field} }}}}"

        topic = f"{HA_PREFIX}/{host}/{sensor}_{field}/config"
        self.announced[unique_id] = (topic, config)
        log.info(f"Added measurement UID: {cleanout_string(unique_id)}")
        self.transmit(topic, json.dumps(config), retain=True)
        return True
