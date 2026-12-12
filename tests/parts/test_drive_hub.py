"""Behavioural tests for the drive interface (``core.interfaces``), the hub and gear socket."""

from __future__ import annotations

import pytest
from build123d import Vector

from mod3l.core import get
from mod3l.core.assembly import get_assembly
from mod3l.core.gears import SpurGear
from mod3l.core.interfaces import SIZES, DriveInterface
from mod3l.core.printing import INSERTS, Fit, HeatSetInsert, fit, heat_set_insert, screw
from mod3l.parts.drive_hub import DriveHubParams, GearOnHubParams
from mod3l.testing import has_cylinder


def test_every_size_takes_the_stock_insert():
    for size in SIZES:
        DriveInterface(size, "M3")


@pytest.mark.parametrize("hole_d, wall", [(6.0, 2.0), (4.0, 3.0)], ids=["fat", "thick-wall"])
def test_insert_without_room_for_its_wall_is_rejected(monkeypatch, hole_d, wall):
    # Swapping the project's M3 insert is a one-row change; the interface follows it.
    monkeypatch.setitem(INSERTS, "M3", HeatSetInsert("M3", hole_d, 6.5, wall))
    with pytest.raises(ValueError, match="lug around it"):
        DriveInterface("small", "M3")


def test_hub_insert_holes_have_the_inserts_size_and_depth():
    p = DriveHubParams(size="small")
    hub, ins, iface = get("drive-hub").build(p), heat_set_insert("M3"), p.interface
    assert has_cylinder(hub, ins.hole_d / 2)
    r_b, top = iface.spec.bolt_circle_d / 2, p.flange_t + iface.boss_h
    assert not hub.is_inside(Vector(r_b, 0, top - ins.depth + 0.1))  # hole
    assert hub.is_inside(Vector(r_b, 0, top - ins.depth - ins.wall + 0.1))  # floor ≥ wall


def test_gear_seats_on_shoulder_with_boss_clear_of_pocket_floor():
    placed = {c.label: c.shape for c in get_assembly("gear-on-hub").build(GearOnHubParams("small"))}
    hub, gear = DriveHubParams(size="small"), GearOnHubParams("small").gear()
    assert gear.drive is not None
    assert pytest.approx(hub.flange_t) == placed["gear"].bounding_box().min.Z
    # Between the boss top and the pocket floor (inside a lug, off the screw hole) is air.
    r = (gear.drive.spec.pilot_d / 2 + gear.drive.spec.bolt_circle_d / 2) / 2 - 1
    z = hub.flange_t + gear.drive.spec.depth - fit(Fit.SLIDING) / 2
    for shape in placed.values():
        assert not shape.is_inside(Vector(r, 0, z))


def test_gear_socket_has_clearance_holes():
    g = SpurGear(n_teeth=32, face_width=10, interface="small", bore=0)
    shape = g.build()
    assert has_cylinder(shape, screw("M3").clearance_d / 2)
    assert shape.volume < SpurGear(n_teeth=32, face_width=10, bore=0).build().volume


@pytest.mark.parametrize(
    "bad",
    [
        {"interface": "huge"},
        {"interface": "large", "n_teeth": 20},  # socket wider than the root allows
        {"interface": "large", "n_teeth": 32, "face_width": 7},  # no floor for countersinks
        {"interface": "small", "n_teeth": 32, "bore": 9},  # bore into the screws
    ],
)
def test_gear_rejects_interfaces_that_do_not_fit(bad):
    with pytest.raises(ValueError):
        SpurGear(**bad)


@pytest.mark.parametrize(
    "cls, bad",
    [
        (DriveInterface, {"size": "huge"}),
        (DriveHubParams, {"size": "huge"}),
        (DriveHubParams, {"bore": 12, "size": "small"}),
        (GearOnHubParams, {"size": "huge"}),
    ],
)
def test_invalid_params_raise(cls, bad):
    with pytest.raises(ValueError):
        cls(**bad)
