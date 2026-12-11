def label(value):
    return value.strip().lower()

def slug(value):
    return value.strip().lower().replace(' ', '-')
