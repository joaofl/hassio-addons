#!/usr/bin/python3
"""Bridge Telegraf MQTT metrics to Home Assistant MQTT discovery sensors."""

import argparse
import logging
import signal
import uuid

from paho.mqtt import client as mqtt_client

from bridge import HA_PREFIX, STATE_PREFIX, telegraf_mqtt_bridge

# Home Assistant publishes "online" here when it (re)starts
HA_STATUS_TOPIC = "homeassistant/status"

log = logging.getLogger("telegraf2hassio")


def parse_args():
    all_args = argparse.ArgumentParser()
    all_args.add_argument("--user", required=False)
    all_args.add_argument("--pass", required=False)
    all_args.add_argument("--broker-ip", required=False, default="192.168.1.5")
    all_args.add_argument("--port", required=False, default=1883)
    all_args.add_argument("--topic", required=False, default="telegraf/#")
    all_args.add_argument("--calc", required=False, default="")
    all_args.add_argument("--log-level", required=False, default="info")
    all_args.add_argument("--version", required=False, default="dev",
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
        level=logging.INFO,
        datefmt='%H:%M:%S')

    client = make_client()
    if args['user']:
        client.username_pw_set(args['user'], args['pass'])

    def transmit(topic, payload, retain=False):
        client.publish(topic, payload, retain=retain)

    # Pass the data transmit callback and the list of values to calculate
    tp = telegraf_mqtt_bridge(transmit, args['calc'], args['version'])

    def on_connect(client, userdata, flags, rc, properties=None):
        if rc != 0:
            log.error(f"MQTT broker refused the connection: {rc}")
            return
        log.info("Connected to MQTT Broker!")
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

    signal.signal(signal.SIGTERM, lambda *_: client.disconnect())

    client.reconnect_delay_set(min_delay=1, max_delay=60)
    # Keep retrying until the broker is up, e.g. while Home Assistant boots
    client.connect_async(args['broker_ip'], int(args['port']))

    log.info("Setup finished")
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
