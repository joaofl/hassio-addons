# Changelog

## [0.1.6] Bug fixing
- Support text (string) fields, e.g. `os` from `inputs.system`. They are now announced
  as text sensors instead of failing on the `round(2)` template.

(Thanks to @plord12 for reporting the bug)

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
