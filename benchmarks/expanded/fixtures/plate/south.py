"""South workstation report."""
def visible(document):
    return [(row, column, value) for row, readings in enumerate(document["cells"])
            for column, value in enumerate(readings) if type(value) is int]
