# Telegraf2Hassio

Show the metrics of your servers in Home Assistant: CPU, memory, disks, network,
temperatures and anything else [Telegraf](https://www.influxdata.com/time-series-platform/telegraf/)
can collect.

Telegraf on each server publishes its metrics to the MQTT broker of Home Assistant.
This app (add-on) turns them into MQTT discovery sensors: each server becomes a device in
Home Assistant, with one sensor per metric. No InfluxDB or Grafana needed.

## How it works

```text
 server: Telegraf  --MQTT-->  broker  -->  Telegraf2Hassio  --MQTT discovery-->  Home Assistant
          telegraf/<host>/<plugin>          telegraf2ha/...  homeassistant/sensor/...
```

## Installation

1. Add this repository to Home Assistant:

   [![Add repository](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjoaofl%2Fhassio-addons)

   or add `https://github.com/joaofl/hassio-addons` by hand, under **Settings → Apps →
   Install app → ⋮ → Repositories**
   ([instructions](https://www.home-assistant.io/common-tasks/os/apps/#adding-an-app-repository)).
2. If you have no MQTT broker yet, install the **Mosquitto broker** app and the MQTT integration.
3. Install and start **Telegraf2Hassio**. With the Mosquitto broker app, it needs no MQTT settings.
4. Set up Telegraf on your servers, as below.

## Setting up Telegraf

### 1. An MQTT login for Telegraf

Give Telegraf its own login, rather than a Home Assistant user's password: under
**Settings → Apps → Mosquitto broker → Configuration → Logins**, add

```yaml
- username: telegraf
  password: <a long random password, e.g. from: openssl rand -hex 24>
```

then save and restart the Mosquitto broker app.

### 2. Install Telegraf

Install it from [InfluxData's package repositories](https://docs.influxdata.com/telegraf/v1/install/),
so your package manager keeps it updated. Avoid installing a downloaded package directly:
it is never updated.

### 3. Configure it

Start from the example [telegraf.conf](resources/telegraf.conf): it reports about 20
metrics every 30 s. What the app needs from Telegraf:

```toml
[[outputs.mqtt]]
  servers = ["tcp://homeassistant.local:1883"]
  topic = "telegraf/{{ .Hostname }}/{{ .PluginName }}"   # under telegraf_topic
  username = "telegraf"
  password = "${MQTT_PASSWORD}"
  data_format = "json"                                    # required
```

Keep the password out of the config: put `MQTT_PASSWORD=...` in `/etc/default/telegraf`
(loaded by the telegraf service on Fedora, RHEL and Debian), readable by root only:

```sh
sudo install -m 600 /dev/null /etc/default/telegraf
echo 'MQTT_PASSWORD=<the password of step 1>' | sudo tee /etc/default/telegraf >/dev/null
```

Check the config with `telegraf --config /etc/telegraf/telegraf.conf --test`, which
prints the metrics without sending them, then start Telegraf:
`sudo systemctl enable --now telegraf`.

### Keep it small

Every field Telegraf sends becomes an entity in Home Assistant, and every value a row
in its database. A default Telegraf config sends hundreds of fields: send only what you
look at, with `fieldinclude` and `tagpass` (see the example), and an interval of 30 s or
more.

On AMD GPUs, read the driver's sysfs files (see the example) rather than using
`inputs.amd_rocm_smi`: it runs `rocm-smi` on every interval, which was seen leaving the
GPU at 100% load.

## Configuration

All options are optional except `telegraf_topic` and `log_level`.

| Option | Description |
| --- | --- |
| `telegraf_topic` | MQTT topic filter Telegraf publishes to. Default `telegraf/#`. |
| `log_level` | `info` by default; `debug` logs every message received. |
| `mqtt_broker`, `mqtt_port` | An external MQTT broker. Leave out to use Home Assistant's (e.g. the Mosquitto broker app). |
| `mqtt_user`, `mqtt_pass` | Login for that broker. Leave out to use the credentials Home Assistant provides, or for a broker without authentication. |
| `calc_rate` | Comma-separated sensor IDs to add a rate of change for. Prefer Telegraf's derivative aggregator, see below. |
| `expire_after` | Seconds without data after which a sensor shows as unavailable, e.g. when its server is down. A few times the Telegraf interval works well. Off by default. |
| `cleanup_after` | Hours without data after which a sensor is removed from Home Assistant, see below. Off by default; 168 (a week) is a good value. |

### Sensor names

Each Telegraf host becomes a device, and each field a sensor named after the plugin,
the tags that tell its metrics apart (`device`, `interface`, `cpu`, `sensor`, ...) and
the field, e.g.:

| Telegraf metric | Entity |
| --- | --- |
| `cpu,cpu=cpu-total usage_active` | `sensor.myserver_cpu_cpu_total_usage_active` |
| `disk,device=sda1 used_percent` | `sensor.myserver_disk_sda1_used_percent` |
| `net,interface=eth0 bytes_recv` | `sensor.myserver_net_eth0_bytes_recv` |
| `temp,sensor=coretemp_package_id_0 temp` | `sensor.myserver_temp_coretemp_package_id_0_temp` |

Numeric sensors keep long-term statistics, and well known fields get a unit:
percentages, bytes (and fields ending in `_bytes`), byte rates, uptime and temperatures.
Text fields, such as `os` from `inputs.system`, become text sensors.

### Rates

Telegraf reports counters, such as the bytes received by a network interface or read
from a disk. Let Telegraf turn them into rates per second, with its
[derivative aggregator](https://github.com/influxdata/telegraf/tree/master/plugins/aggregators/derivative)
(as in the example config):

```toml
[[aggregators.derivative]]
  period = "30s"          # the agent's interval
  max_roll_over = 10      # lets each rate span from one interval to the next
  namepass = ["net", "diskio"]
```

Each counter gets a rate field ending in `_rate`, e.g.
`sensor.myserver_net_eth0_bytes_recv_rate`, in B/s.

The app can also calculate rates itself, as earlier versions did: list sensor IDs in
`calc_rate`, e.g. `myserver_net_eth0_51_bytes_recv`, and each gets a rate sensor ending
in `_dt`. The ID has a 2-character suffix after the metric name (`51` here), which the
app logs when a sensor is first seen: look for `Added measurement UID:` in its log.
The aggregator is simpler to set up, and keeps the configuration of a server in one
place.

### Removing old sensors (`cleanup_after`)

Home Assistant keeps a discovered sensor until its discovery message is removed, so
sensors of Telegraf inputs, fields or servers you removed would stay forever. With
`cleanup_after`, the app removes sensors that got no data for that many hours, and
their device once it has none left. Sensors it finds when the option is first enabled
get the full period from then on. A removed sensor comes back when it reports again,
but Home Assistant forgets the name or area you gave it: do not set this shorter than
your servers may be off.

## Troubleshooting

- **Nothing shows up.** Check the app's log. With `log_level: debug` it logs every
  message received; no messages means Telegraf does not reach the broker: check
  Telegraf's log (`journalctl -u telegraf`) for `not Authorized` or connection errors,
  and that its MQTT topic is under `telegraf_topic`.
- **A sensor is `unknown` at first.** Home Assistant may miss the first value after a
  sensor is discovered; it fills in at the next Telegraf interval. Some inputs, like
  `cpu`, also only report from their second interval.
- **Entity IDs repeat the host name** (`sensor.myserver_myserver_...`). They were
  created by a version before 0.2.0; new sensors no longer do this, and Home Assistant
  keeps existing entity IDs. Rename them in the entity settings if you like.

## Example dashboard

[example_dashboard.yaml](resources/example_dashboard.yaml) shows the metrics of the
example Telegraf config with built-in cards only: gauges, graphs of CPU, memory, load and
disk I/O, and 7 and 30 days of averages, in a sections view. Paste it in a new
dashboard's raw configuration editor and replace `myserver` with your server's name; the
file's header tells what else to adapt. The graphs also look good with
[mini-graph-card](https://github.com/kalkih/mini-graph-card) from HACS.

Sensors show Telegraf's units (bytes, seconds); pick friendlier ones in each sensor's
settings, e.g. Mbit/s for network rates, MB/s for disk rates, GiB for memory and d for
the uptime.

![Example dashboard (older version)](https://github.com/joaofl/hassio-addons/blob/master/telegraf2hassio/resources/dashboard-example.png?raw=true)

## Development

The bridge has tests, which need only Python 3. From this folder:

```sh
python3 -m unittest discover tests
```
