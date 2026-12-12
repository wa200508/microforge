"""North workstation report."""
def rejected(document):
    return [(column, row) for column, values in enumerate(document["scan"])
            for row, value in enumerate(values) if value == "!"]
