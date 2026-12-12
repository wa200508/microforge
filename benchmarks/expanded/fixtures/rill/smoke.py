from rill import evaluate


assert evaluate({
    "stations": ["lake", "port", "field", "well"],
    "edges": [["lake", "port"], ["port", "field"]],
    "queries": [["lake", "field"], ["port", "well"], ["well", "well"], ["?","?"]],
}) == [True, False, True, False]
