"""Project-local register and input-byte contracts for upper-computer tooling."""
from dataclasses import dataclass
import math
import struct


def require(condition, message):
    if not condition:
        raise ValueError(message)


def literal_int(value, lower, upper, label):
    require(type(value) is int and lower <= value <= upper, f"{label}: expected integer {lower}..{upper}")
    return value


WIDTH = {"u16": 1, "i16": 1, "bit": 1, "u32": 2, "i32": 2, "f32": 2}


@dataclass(frozen=True)
class Field:
    name: str
    offset: int
    kind: str
    width: int
    access: str
    bit: int | None
    inverted: bool
    scale: float
    word_order: str
    choices: dict

    def decode(self, words):
        if self.kind == "bit":
            return bool(words[0] & (1 << self.bit)) != self.inverted
        if self.word_order == "low-first":
            words = words[::-1]
        data = b"".join(word.to_bytes(2, "big") for word in words)
        if self.kind == "f32":
            number = struct.unpack(">f", data)[0]
        else:
            number = int.from_bytes(data, "big", signed=self.kind.startswith("i"))
        if not math.isfinite(number):
            return None
        scaled = number if self.scale == 1 else number * self.scale
        return scaled if math.isfinite(scaled) else None


class Contract:
    def __init__(self, data):
        require(data["version"] == 1, "expected contract version 1")
        self.data = data
        self.fields = {}
        self.allowed = {}
        occupations = {}
        for spec in data["fields"]:
            name = spec["name"]
            kind = spec.get("type", "u16")
            access = spec.get("access", "read")
            require(isinstance(name, str) and name.strip() and name not in self.fields,
                    f"invalid or duplicate field name: {name}")
            require(kind in WIDTH and access in {"read", "request", "clear_only"}, f"invalid type or access: {name}")
            width = WIDTH[kind]
            offset = literal_int(spec["offset"], 0, 65536 - width, name)
            bit = literal_int(spec["bit"], 0, 15, name) if kind == "bit" else None
            inverted = spec.get("inverted", False)
            require(type(inverted) is bool and (not inverted or kind == "bit"), f"invalid inversion: {name}")
            scale = spec.get("scale", 1)
            require(type(scale) in (int, float) and math.isfinite(scale) and scale != 0 and
                    (kind != "bit" or scale == 1), f"invalid scale: {name}")
            order = spec.get("word_order", "high-first")
            require(order == "high-first" or (width == 2 and order == "low-first"), f"invalid word order: {name}")
            choices = spec.get("labels", {})
            require(isinstance(choices, dict) and all(isinstance(label, str) for label in choices.values()),
                    f"invalid labels: {name}")
            require(access == "read" or (kind == "u16" and scale == 1), f"only unscaled u16 can be written: {name}")
            for address in range(offset, offset + width):
                previous = occupations.setdefault(address, [])
                require(not previous or (bit is not None and None not in previous and bit not in previous),
                        f"overlapping register field at {address}: {name}")
                previous.append(bit)
            if "allowed_values" in spec:
                self.allowed[name] = {literal_int(v, 0, 65535, name) for v in spec["allowed_values"]}
            self.fields[name] = Field(name, offset, kind, width, access, bit, inverted, scale, order, choices)

        self.groups = {}
        for name, keys in data["groups"].items():
            require(isinstance(keys, list) and keys and len(set(keys)) == len(keys), f"empty or duplicate fields in {name}")
            fields = [self.fields[k] for k in keys]
            addresses = {i for field in fields for i in range(field.offset, field.offset + field.width)}
            first, last = min(addresses), max(addresses)
            require(len(addresses) == last - first + 1 and len(addresses) <= 125, f"group {name} has an address gap or exceeds 125 words")
            self.groups[name] = first, len(addresses), fields

        self.inputs = {}
        spots = set()
        for item in data.get("s7_inputs", []):
            name = item["name"]
            pos = (literal_int(item["byte_offset"], 0, 65535, name), literal_int(item["bit"], 0, 7, name))
            active = item.get("active_high", True)
            require(isinstance(name, str) and name.strip() and name not in self.inputs and name not in self.fields and
                    pos not in spots and type(active) is bool,
                    f"invalid or duplicate input bit: {name}")
            spots.add(pos)
            self.inputs[name] = (*pos, active)

    def decode_inputs(self, first, hex_bytes):
        literal_int(first, 0, 65535, "start byte")
        values = bytes.fromhex(hex_bytes)
        require(0 < len(values) <= 1024 and first + len(values) <= 65536, "input snapshot range is invalid")
        return {
            name: (bool(values[byte - first] & (1 << bit)) == active if first <= byte < first + len(values) else None)
            for name, (byte, bit, active) in self.inputs.items()
        }

    def check_bindings(self, fields):
        refs = {**{k: "holding" for k in self.fields}, **{k: "s7_input" for k in self.inputs}}
        return [
            {"control": b["control"], "signal": b["signal"], "expected_channel": refs.get(b["signal"]),
             "valid": refs.get(b["signal"]) is not None and
             refs[b["signal"]] == b["channel"] and
             (not b.get("writes", False) or (b["signal"] in self.fields and self.fields[b["signal"]].access != "read"))}
            for b in fields
        ]

    def write_plan(self, writes):
        require(0 < len(writes) <= 100, "write plan expects 1..100 entries")
        plan = []
        for entry in writes:
            field = self.fields[entry["signal"]]
            value = literal_int(entry["value"], 0, 65535, field.name)
            require(field.access != "read" and (field.access != "clear_only" or value == 0),
                    f"writing {value} to {field.name} violates its access contract")
            require(field.name not in self.allowed or value in self.allowed[field.name], "command value not allowed")
            plan.append({"signal": field.name, "offset": field.offset, "value": value})
        return plan
