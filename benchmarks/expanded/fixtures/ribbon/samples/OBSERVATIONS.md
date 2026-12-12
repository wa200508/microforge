# Sample observations

Each entry shows the stored bytes and the reader's JSON.

## shift-a.rbl

```text
52 42 4e 21 01 02 00 00 00 01 40 00 00 07 07 ff ff 01 02 4f 4b 21 00 06 02 04 00 05 f3 ff d6 9f cc 35 cc
```

```json
{
  "version": 1,
  "epoch": 320,
  "label": null,
  "records": [
    {
      "time": 319,
      "kind": "alarm",
      "note": null,
      "level": 1,
      "message": "OK"
    },
    {
      "time": 324,
      "kind": "reading",
      "note": null,
      "channel": 5,
      "value": -13
    }
  ]
}
```

## evening.rbl

```text
52 42 4e 21 02 03 00 ff ff fd a8 01 07 73 c3 a9 61 6e 63 65 00 0a 8b ff ff fb 00 00 c5 02 ce 94 6b 00 07 02 00 00 0c 3f 0e 00 36 00 07 87 00 00 00 00 00 00 57 59 7f 83 31
```

```json
{
  "version": 2,
  "epoch": -600,
  "label": "séance",
  "records": [
    {
      "time": -605,
      "kind": "bitmap",
      "note": "Δ",
      "mask": 197
    },
    {
      "time": -588,
      "kind": "reading",
      "note": null,
      "channel": 63,
      "value": 14
    },
    {
      "time": -600,
      "kind": "alarm",
      "note": "",
      "level": 0,
      "message": ""
    }
  ]
}
```

## empty.rbl

```text
52 42 4e 21 02 00 00 00 00 00 00 01 00 a9 b6 ae 17
```

```json
{
  "version": 2,
  "epoch": 0,
  "label": "",
  "records": []
}
```
