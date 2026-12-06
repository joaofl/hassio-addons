#!/usr/bin/python3
"""Bridge Telegraf MQTT metrics to Home Assistant MQTT discovery sensors."""

import argparse
import logging
import os
import signal
import uuid

from paho.mqtt import client as mqtt_client

from bridge import AVAILABILITY_TOPIC, HA_PREFIX, STATE_PREFIX, telegraf_mqtt_bridge

# Home Assistant publishes "online" here when it (re)starts
HA_STATUS_TOPIC = "homeassistant/status"

# The add-on's log levels (bashio's) mapped to Python's
LOG_LEVELS = {
    "trace": logging.DEBUG,
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "notice": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "fatal": logging.CRITICAL,
}

log = logging.getLogger("telegraf2hassio")


def parse_args():
    # Defaults come from the environment, as set by run.sh
    env = os.environ.get
    all_args = argparse.ArgumentParser()
    all_args.add_argument("--user", default=env("MQTT_USER"))
    all_args.add_argument("--pass", default=env("MQTT_PASS"))
    all_args.add_argument("--broker-ip", default=env("MQTT_HOST", "localhost"))
    all_args.add_argument("--port", type=int, default=int(env("MQTT_PORT") or 1883))
    all_args.add_argument("--topic", default=env("TELEGRAF_TOPIC", "telegraf/#"))
    all_args.add_argument("--calc", default=env("CALC_RATE", ""),
                          help="comma separated measurement UIDs to add a rate of change for")
    all_args.add_argument("--expire-after", type=int, default=int(env("EXPIRE_AFTER") or 0),
                          help="seconds without data after which sensors become unavailable, 0 to disable")
    all_args.add_argument("--log-level", default=env("LOG_LEVEL", "info"), choices=LOG_LEVELS)
    all_args.add_argument("--version", default=env("ADDON_VERSION", "dev"),
                          help="add-on version, shown as the device's software version")
    return vars(all_args.parse_args())


def make_client():
    client_id = f"telegraf2hassio-{uuid.uuid4().hex[:8]}"
    # paho-mqtt 2.x needs the callback API version as first argument, 1.x does
    # not know it. The callbacks below accept both signatures.
    if hasattr(mqtt_client, "CallbackAPIVersion"):
        return mqtt_client.Client(mqtt_client.CallbackAPIVersion.VERSION2, client_id=client_id)
    return mqtt_client.Client(client_id=client_id)


def main():
    args = parse_args()

    logging.basicConfig(
        format='[%(asctime)s] %(levelname)-2s %(message)s',
        level=LOG_LEVELS[args['log_level']],
        datefmt='%H:%M:%S')

    client = make_client()
    if args['log_level'] == "trace":
        client.enable_logger(logging.getLogger("paho"))
    if args['user']:
        client.username_pw_set(args['user'], args['pass'])
    # Sensors become unavailable in HA when the add-on loses its connection
    client.will_set(AVAILABILITY_TOPIC, "offline", retain=True)

    def transmit(topic, payload, retain=False):
        client.publish(topic, payload, retain=retain)

    # Pass the data transmit callback and the list of values to calculate
    tp = telegraf_mqtt_bridge(transmit, args['calc'], args['version'], args['expire_after'])

    def on_connect(client, userdata, flags, rc, properties=None):
        if rc != 0:
            log.error(f"MQTT broker refused the connection: {rc}")
            return
        log.info("Connected to MQTT Broker!")
        client.publish(AVAILABILITY_TOPIC, "online", retain=True)
        # Subscribe on every connect: after a broker restart the new session
        # has no subscriptions.
        client.subscribe([(args['topic'], 0), (HA_STATUS_TOPIC, 0)])
        # The broker may have lost the retained discovery configs too
        tp.announce_all()

    def on_disconnect(client, userdata, *rest):
        # paho 1.x passes (rc), 2.x passes (flags, reason_code, properties)
        rc = rest[0] if len(rest) == 1 else rest[1]
        if rc != 0:
            log.warning(f"Disconnected from MQTT broker ({rc}), reconnecting")

    def on_message(client, userdata, msg):
        log.debug(f"Received on {msg.topic}: {msg.payload[:300]!r}")
        if msg.topic == HA_STATUS_TOPIC:
            if msg.payload == b"online":
                log.info("Home Assistant started, announcing the sensors again")
                tp.announce_all()
            return
        # Our own publishes, in case the Telegraf topic filter is broad (e.g. "#")
        if msg.topic.startswith((f"{STATE_PREFIX}/", f"{HA_PREFIX}/")):
            return
        try:
            tp.handle(msg.topic, msg.payload)
        except Exception:
            # Never let one message stop the loop
            log.exception(f"Failed to handle message on {msg.topic}")

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    def stop(*_):
        log.info("Stopping")
        # A clean disconnect does not trigger the will, so say it ourselves
        client.publish(AVAILABILITY_TOPIC, "offline", retain=True)
        client.disconnect()

    signal.signal(signal.SIGTERM, stop)

    client.reconnect_delay_set(min_delay=1, max_delay=60)
    # Keep retrying until the broker is up, e.g. while Home Assistant boots
    client.connect_async(args['broker_ip'], args['port'])

    log.info("Setup finished")
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
