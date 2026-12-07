# Changelog

## [0.2.0] Reliability, multiple hosts and text fields

Fixes
- Support text (string) fields, e.g. `os` from `inputs.system`. They are now announced
  as text sensors instead of failing on the `round(2)` template (#43).
- A message that is not a Telegraf metric no longer stops the add-on. Telegraf's
  batched JSON format is supported too (#25).
- Each Telegraf host gets its own device. Before, all hosts were merged into one
  device, renamed after the last host that announced (#37).
- Keep receiving data after the MQTT broker restarts, and wait for the broker when
  it is not up yet at boot.
- Announce the sensors again when Home Assistant restarts.
- Host names with dots (e.g. `nas.lan`) and field names with `-` or `.` work.
- `calc_rate`: no crash on duplicate timestamps, no negative spikes after a counter
  reset, and correct rates for counters starting at 0.
- The `log_level` option now has an effect.
- Works with paho-mqtt 2.x.

New
- Uses Home Assistant's MQTT service (e.g. the Mosquitto broker add-on) when no
  broker is configured, so no MQTT settings are needed in the common setup.
- Numeric sensors get a state class (long-term statistics), and well known fields a
  unit and device class (%, B, B/s, s, °C).
- Sensors show as unavailable while the add-on is stopped, and optionally after
  `expire_after` seconds without data.
- New `cleanup_after` option: removes sensors (and empty devices) that got no data
  for that many hours, e.g. after removing a Telegraf input or host.
- Rates from Telegraf's derivative aggregator (fields ending in `_rate`) get a unit,
  e.g. B/s for network and disk throughput: an alternative to `calc_rate` that needs
  no sensor IDs.
- Option names and descriptions in the configuration UI.
- Documentation on setting up Telegraf (MQTT login, password, keeping it small, rates),
  a lightweight example Telegraf config, and an example dashboard.

Dependencies
- paho-mqtt 2.2.0 from PyPI, replacing Alpine's 1.6.1. Base image pinned to Alpine 3.24
  instead of `latest`.
- Dropped the armhf, armv7 and i386 architectures, which Home Assistant no longer
  supports (their base images stopped at Alpine 3.22).

Changes to check when updating
- Host networking was removed (together with the unused `/dev/mem`, config and share
  access). A broker set to `localhost` is replaced by Home Assistant's MQTT service;
  a broker running on the host itself, outside of an add-on, must now be set by IP.
- Metrics that differ only by the `cpu`, `chip`, `sensor`, `name` or `container_name`
  tag (per-CPU usage, sensor chips, diskio disks, ...) are now separate sensors. Those
  sensors get new entities; the old, merged ones can be deleted.
- Entity names no longer repeat the host name. Existing entity IDs are not changed.

(Thanks to @plord12, @nicoolaro and @ironboy1 for reporting bugs)

## [0.1.4] Bug fixing
- Fix issue with wildcard characters in sensor names.

(Thanks to @justinbyoung for reporting the bug)

## [0.1.3] Bug fixing
- Fix issue with disks being ignored due to a dash in the name.

## [0.1.2] Bug fixing
- Fix issue with the instalation of paho-mqtt.

(Thanks to @LazyLizardJago for reporting the bug and the solution)

## [0.1.0] Initial release
- Basic functionalities working stable
- Known issue: Log level settings still have no effect
