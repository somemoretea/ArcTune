# Contributing

For a hardware report, open Hardware and export the compatibility report. Review the file before sharing it. Include the GPU family, distribution, kernel version, sensors that worked and any missing readings. Omit serial numbers, usernames, machine names and private logs.

Label evidence as detection, verified readback, completed workload, repeated workload or independent reproduction. Include duration, repetitions, power limit, workload and failures. A successful readback alone establishes the applied settings.

For code changes, run `python3 -m unittest discover -s tests -v` and exercise independent card controls. Keep hardware access optional. Use synthetic fixtures and retain the original notices. New devices start with monitoring until independent capability and recovery checks are available.
