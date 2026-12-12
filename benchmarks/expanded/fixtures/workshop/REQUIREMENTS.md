# Workshop planning challenge

Build a SQLite-backed manufacturing resource planner. The interface is
`python -m workshop --db FILE`. One JSON object is read from stdin and one
JSON object is written to stdout. The object has `op` plus the documented
fields for that operation. Successful state-changing commands return
`{"ok":true}`. Invalid operations exit 2, print `invalid operation` to
stderr, leave stdout empty, and preserve previously committed state.
The standard library is sufficient.

IDs are lowercase letters or digits with optional hyphens, starting with
a letter. They are at most 24 characters. All integer values exclude bool.
Quantities are 1 through 100,000. Input costs and times are nonnegative
integers at most 1,000,000,000,000, in cents and ticks respectively.
Results must fit a signed 64-bit SQLite integer when persisted.
Unknown operations or fields are invalid.
Each operation must commit all its changes together and survive restart.

## Inventory and purchasing

| Operation | Fields | Effect |
| --- | --- | --- |
| item | id, kind | Create a new item, `raw` or `assembly`, with zero inventory and value. |
| purchase | id, item, qty, unit_cost | Place an order for a raw item. |
| receive | id, qty | Receive some or all outstanding units of the given purchase. Add quantity and quantity times purchase unit cost. |
| stock | item | Return `on_hand`, `reserved`, `available`, `expected`, and `value` as integers. |

Available stock equals on-hand minus reserved. Expected stock is the sum of
each item's unreceived purchase quantities. Re-receiving beyond the
purchase's outstanding amount is invalid.

## Bills of materials

`bom` takes `item` and `parts`, an object mapping component IDs to positive
integer units per parent. Replace the complete recipe of an assembly.
The recipe must be nonempty and acyclic. Components must already exist.
A recipe may include assemblies. Changes to a recipe affect subsequently
created work orders. `explode` takes `item` and `qty`, and returns
`{"raw":{...}}` with total raw requirements, including all branches. A raw
item expands to itself. An assembly without a recipe is invalid when
expanding or creating an order for that assembly.

## Machines and work

`machine` takes `id` and `rate` in cents per tick. Each machine can work on
one order at a time. `work` takes `id`, assembly `item`, and `qty`. It creates
a planned order and takes a private snapshot of its direct recipe
multiplied by quantity. Build subassemblies in separate work orders.
Launching work never automatically creates suborders or imports raw goods.

| Operation | Fields | Valid transition |
| --- | --- | --- |
| reserve | id | Planned to reserved. Reserve the complete frozen component requirement. Reject if any component is unavailable. |
| schedule | id, machine, start, end | Reserved to scheduled. Reserve a nonempty half-open slot `[start,end)`, without overlap against scheduled, running or completed orders. |
| start | id | Scheduled to running. |
| complete | id | Running to completed. Consume that order's reservations once and add the finished quantity to inventory. |
| cancel | id | Planned, reserved, scheduled or running to cancelled. Release any held material and machine slot. |
| order | id | Return `status`, `item`, `qty`, `requirements`, `machine`, `start`, `end`, and `cost`. |

Order status strings are `planned`, `reserved`, `scheduled`, `running`,
`completed`, and `cancelled`. The last four query fields are null when no
slot or calculated cost is present. Cancelled orders show a null slot and
cost. Completing or cancelling a terminal order is invalid. Completed
orders retain their slots for historical conflict checks.

## Costs

When consuming some units of a component, take that item's current
inventory value times units consumed divided by current on-hand quantity,
rounding down to cents. Reduce both quantity and value, so any fractional
remainder remains with the available stock. Add duration times the
machine's rate to the component costs. The finished item's inventory
value increases by total cost. Cost remains on the completed order.

Run the public check with `python smoke.py`. It exercises purchase receipt
and basic SQLite persistence. Independent evaluation will run longer
productions and invalid transitions across process restarts.
