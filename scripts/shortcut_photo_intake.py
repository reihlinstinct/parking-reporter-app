"""Offline contract for a secret-free photo intake client.

This is not an installed Shortcut, network client, queue, or filing route.
The phone UI implements the ports. Only an approved producer may upload an
immutable, reviewed batch to a separately verified private intake service.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import math
import re

from live_batch_input import need


@dataclass(frozen=True)
class Fix:
    latitude: float
    longitude: float
    captured_at: datetime | None = None


def coordinates(fix):
    return (isinstance(fix, Fix) and all(type(x) in (int, float) and math.isfinite(x)
             for x in (fix.latitude, fix.longitude)) and -90 <= fix.latitude <= 90 and
             -180 <= fix.longitude <= 180)


def aware(value):
    return isinstance(value, datetime) and value.utcoffset() is not None


def prepare(photos, *, choose, manual_address, current_gps, resolve_gps, resolve_text, confirm, now):
    """Review one or many originals, in selection order; never uploads or writes.

    `photos` gives `(opaquePhotoId, embeddedFixOrNone)` pairs. A missing or
    malformed fix never silently uses the device location. Manual and GPS
    results both need address confirmation. Cancellation discards preparation.
    `current_gps` requests a current phone fix only after the user chooses it.
    """
    need(callable(now), 'phone clock adapter required')
    prepared, seen = [], set()
    for photo_id, photo_fix in photos:
        need(isinstance(photo_id, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', photo_id) and
             photo_id not in seen, 'photo intake identity refused')
        seen.add(photo_id)
        if coordinates(photo_fix):
            source = 'photo_gps'
            address = resolve_gps(photo_fix)
        else:
            source = choose(photo_id, ('manual', 'current_phone_gps'))
            if source is None:
                return None
            need(source in ('manual', 'current_phone_gps'), 'location choice refused')
            if source == 'manual':
                text = manual_address(photo_id)
                if text is None:
                    return None
                need(isinstance(text, str) and 0 < len(text.strip()) <= 160 and
                     not any(ord(char) < 32 for char in text), 'type a street and house number')
                address = resolve_text(text.strip())
            else:
                fix = current_gps()
                stamp = now()
                need(coordinates(fix) and aware(fix.captured_at) and aware(stamp) and
                     timedelta(0) <= stamp - fix.captured_at < timedelta(minutes=15),
                     'current location unavailable; use manual or try again after a fresh fix')
                address = resolve_gps(fix)
        if address is None:
            return None
        need(isinstance(address, dict) and {'CaseStreetCode', 'CaseStreetName', 'CaseHouseNumber',
             'CoordinateX', 'CoordinateY'} <= set(address) and
             isinstance(address['CaseStreetCode'], str) and re.fullmatch(r'[0-9]{1,10}', address['CaseStreetCode']) and
             isinstance(address['CaseStreetName'], str) and 0 < len(address['CaseStreetName'].strip()) <= 100 and
             isinstance(address['CaseHouseNumber'], str) and re.fullmatch(r'[0-9][0-9A-Za-zא-ת /-]{0,15}', address['CaseHouseNumber']) and
             all(type(address[k]) is int for k in ('CoordinateX', 'CoordinateY')),
             'municipal address resolution unavailable')
        # In particular do not let a nearest GPS suggestion serve as an exact
        # typed result, or transfer resolver diagnostics into an intake payload.
        if source == 'manual':
            need(address.get('AddressMatchType') == 'exact_text', 'manual address is not an exact match')
        review = address.copy()
        if confirm(photo_id, review, source) is not True:
            return None
        prepared.append(dict(photoId=photo_id, address={k: address[k] for k in
            ('CaseStreetCode', 'CaseStreetName', 'CaseHouseNumber', 'CoordinateX', 'CoordinateY')},
            locationSource=source))
    need(bool(prepared), 'at least one photo required')
    return prepared
