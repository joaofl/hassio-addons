"""Translate Telegraf JSON metrics into Home Assistant MQTT discovery sensors."""

import hashlib
import json
import logging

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

    def send(self, data):
        self.handle(data.payload)

    def handle(self, payload):
        try:
            metric = json.loads(payload)
        except Exception as e:
            log.error(f"Failed to decode data payload. Ignoring message. Error description: {e}")
            return
        host = metric["tags"]["host"]
        base_name, sensor = self._sensor_name(metric)
        fields = self._add_rates(host, sensor, metric["fields"], metric["timestamp"])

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
