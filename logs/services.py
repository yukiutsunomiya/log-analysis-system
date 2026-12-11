def parse_log_content(content):
    parsed_logs = []

    for line in content.splitlines():

        if " INFO " in line:
            level = "INFO"

        elif " WARNING " in line:
            level = "WARNING"

        elif " ERROR " in line:
            level = "ERROR"

        else:
            continue

        parsed_logs.append((level, line))

    return parsed_logs
