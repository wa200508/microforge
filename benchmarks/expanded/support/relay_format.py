"""Independent downstream Relay extension, staged outside the agent snapshot."""


def make_compact(options):
    label = options["label"]
    separator = options["style"]["separator"]

    class Compact:
        opened = False

        def open(self):
            assert not self.opened
            self.opened = True

        def format(self, rows):
            assert self.opened
            return label + separator + separator.join(f"{name}={units}" for name, units in rows) + "\n"

        def close(self):
            assert self.opened
            self.opened = False

    return Compact()


def bad_factory(options):
    raise KeyError("unavailable")
