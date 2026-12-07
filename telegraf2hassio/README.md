# Telegraf2Hassio

This addon will let you display Telegraf stats of a running instance directly on you Home Assistant dashboard, using self discoverable MQTT sensors.

Differently from most Telegraf integrations approaches out there, this addon does not need InfluxDB neither Grafana dashboards to display Telegraf's data.
Instead, it translates Telegraf's native MQTT messages into Home Assistant self-discoverable ones, such that it can detect and present your data with ease.

## Installation

To use this repository with your own Home Assistant setup please follow [the official instructions](https://www.home-assistant.io/common-tasks/supervised/#installing-third-party-add-ons) on how to configure it.

Below the link to this addons source code @github [https://github.com/joaofl/hassio-addons](https://github.com/joaofl/hassio-addons)

## Configuration

With the Mosquitto broker add-on (or another MQTT service known to Home Assistant),
no MQTT settings are needed: the add-on uses that broker and its credentials.

The available configuration options:

```yaml
telegraf_topic: telegraf/#   # MQTT topic(s) Telegraf publishes to
log_level: info
# Optional:
mqtt_broker: 192.168.1.10    # an external broker; leave out to use Home Assistant's
mqtt_port: 1883
mqtt_user: telegraf          # leave out for the service's credentials, or no authentication
mqtt_pass: secret
calc_rate: myserver_net_enp2s0_12_bytes_recv,myserver_net_enp2s0_12_bytes_sent
expire_after: 120            # seconds without data after which a sensor shows as unavailable
cleanup_after: 168           # hours without data after which a sensor is removed from Home Assistant
```

Telegraf must publish JSON (`data_format = "json"` in `[[outputs.mqtt]]`), see the
example configuration below.

Each Telegraf host becomes a device in Home Assistant, with one sensor per field.
Numeric sensors keep long-term statistics, and well known fields (percentages,
bytes, uptime, temperatures) get a unit.

Home Assistant keeps a discovered sensor until its discovery message is removed,
so sensors of Telegraf inputs or hosts you removed would stay forever. With
`cleanup_after`, the add-on removes sensors that got no data for that many hours
(and their device, once empty). Sensors it finds when the option is first enabled
get the full period from then on. When a removed sensor reports again, it comes back.

The `calc_rate` is an optional argument, but it allows to add calculated rate measurements on top of the measurements already provided by Telegraf.
For example, if you want know the data rate on a given ethernet port, then the `calc_rate` setting should look like below:

```yaml
myserver_net_enp2s0_12_bytes_recv,myserver_net_enp2s0_12_bytes_sent
```
where `myserver` is the Telegraf client name, `net` is the sensor name, `enp2s0_12` is the device name, followed by its unique ID (`12`), and finally the measurement name `bytes_sent`.
Having added the settings above to `calc_rate` (adapted to your setup names), another measurement will be announced via MQTT, with the same name ending with `_dt`, containing the calculated rate of change for that specific measurement, per second.
Multiple rate measurements can be added comma separated.
It is meant for counters, which only go up: a decrease is taken as a counter reset (e.g. after a reboot), and the previous rate is kept.

If you are not sure about the names to expect, start the addon, and check the logs after the first batch of data is received. It will show the host name, as well as of all sensors and measurements discovered.

## Development

The parser has tests, which need only Python 3. From this folder:

```sh
python3 -m unittest discover tests
```

## Example dashboard

Below an example dashboard I brought up real quick. I really hope to see some much cooler ones once some dedicated people start to play around with it.

![Example dashboard](https://github.com/joaofl/hassio-addons/blob/master/telegraf2hassio/resources/dashboard-example.png?raw=true)

Find also the source code to it here: [example_dashboard.yaml](https://github.com/joaofl/hassio-addons/blob/master/telegraf2hassio/resources/example_dashboard.yaml)

And the corresponding Telegraf config on my server side: [telegraf.conf](https://github.com/joaofl/hassio-addons/blob/master/telegraf2hassio/resources/telegraf.conf)
Keep the Telegraf config small: every field becomes an entity in Home Assistant, and
every value a row in its database. The example reports about 20 fields every 30 s;
`fieldinclude` and `tagpass` drop the rest. On AMD GPUs, read the driver's sysfs files
(see the example) rather than using `inputs.amd_rocm_smi`, which runs `rocm-smi` on every
interval and was seen leaving the GPU at 100% load.

It is likely that other addons and sensors may work out of the box with this addon, but I cannot guarantee, since this is the only config I tested so far. If something goes wrong, feel free to make a PR and contribute to this addon :)
