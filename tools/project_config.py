"""Preserve Godot binary settings while replacing individual settings."""
import struct


def _set_variant(data, name, variant):
    if data[:4] != b'ECFG' or len(data) < 8:
        raise ValueError('Unsupported project.binary header')
    count = struct.unpack_from('<I', data, 4)[0]
    cursor = 8
    records = []
    names = set()
    for _ in range(count):
        start = cursor
        if cursor + 4 > len(data):
            raise ValueError('Truncated project.binary record')
        size = struct.unpack_from('<I', data, cursor)[0]
        cursor += 4
        if cursor + size + 4 > len(data):
            raise ValueError('Truncated project.binary key')
        key = data[cursor:cursor + size].decode('utf-8')
        cursor += size
        size = struct.unpack_from('<I', data, cursor)[0]
        cursor += 4 + size
        if cursor > len(data) or key in names:
            raise ValueError('Invalid project.binary record')
        names.add(key)
        if key != name:
            records.append(data[start:cursor])
    if cursor != len(data):
        raise ValueError('Unexpected project.binary trailing data')
    key = name.encode('utf-8')
    records.append(struct.pack('<I', len(key)) + key + struct.pack('<I', len(variant)) + variant)
    return b'ECFG' + struct.pack('<I', len(records)) + b''.join(records)


def set_string(data, name, value):
    text = value.encode('utf-8')
    variant = struct.pack('<II', 4, len(text)) + text + bytes((-len(text)) % 4)
    return _set_variant(data, name, variant)


def set_bool(data, name, value):
    return _set_variant(data, name, struct.pack('<II', 1, int(value)))
