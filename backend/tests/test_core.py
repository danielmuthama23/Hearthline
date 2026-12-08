import math
from datetime import datetime, timedelta, timezone

from hearthline.calibration import Calibration, Observation, parse_temp_comment
from hearthline.dispatch import haversine_km, plan_dispatch
from hearthline.models import Building, Forecast, Resident, Team
from hearthline.privacy import redact
from hearthline.risk import assess_all, assess_building, silence_index
from hearthline.thermal import cool, temp_at, time_to_threshold

T0 = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)


def flat_forecast(temp=-10.0, wind=0.0, hours=200):
    return Forecast(T0, [temp] * hours, [wind] * hours)


def empty_building(archetype="old_masonry"):
    return Building("X", 45.0, -93.0, 100.0, archetype, residents=[], outage_start=T0)


def test_matches_analytic_solution_constant_weather():
    b = empty_building()
    traj = cool(b, 20.0, T0, flat_forecast(-10, 0), 48)
    for h in (6, 12, 30, 48):
        expected = -10 + 30 * math.exp(-h / b.tau_hours)
        assert abs(temp_at(traj, h) - expected) < 1e-6


def test_leakier_building_cools_faster():
    f = flat_forecast()
    t_leaky = time_to_threshold(cool(empty_building("mobile_home"), 20, T0, f, 100), 12)
    t_tight = time_to_threshold(cool(empty_building("modern_insulated"), 20, T0, f, 100), 12)
    assert t_leaky < t_tight


def test_wind_accelerates_cooling():
    b = empty_building()
    calm = time_to_threshold(cool(b, 20, T0, flat_forecast(-10, 0), 100), 12)
    windy = time_to_threshold(cool(b, 20, T0, flat_forecast(-10, 12), 100), 12)
    assert windy < calm


def test_silent_vulnerable_ranks_above_able_to_call():
    f = flat_forecast(-12)
    silent = Building("S", 45, -93, 50, "leaky_flat", [Resident(82, True, True, True, False)], T0)
    caller = Building("C", 45, -93, 50, "leaky_flat", [Resident(82, False, False, False, True)], T0)
    now = T0 + timedelta(hours=3)
    ranked = assess_all([caller, silent], now, f)
    assert ranked[0].building_id == "S"
    assert silence_index(silent) > silence_index(caller)


def test_pessimistic_window_never_exceeds_median():
    b = Building("A", 45, -93, 60, "timber_house", [Resident(70)], T0)
    a = assess_building(b, T0 + timedelta(hours=2), flat_forecast(-10))
    assert a.remaining_pessimistic_h <= a.remaining_median_h


def test_dispatch_respects_deadlines_and_escalates_unreachable():
    f = flat_forecast(-20, 10)
    now = T0 + timedelta(hours=4)
    near = Building("N", 45.00, -93.00, 40, "mobile_home", [Resident(85, True, True, True, False)], T0)
    far = Building("F", 46.50, -93.00, 40, "mobile_home", [Resident(85, True, True, True, False)], T0)  # ~166 km
    ass = assess_all([near, far], now, f)
    plan = plan_dispatch(ass, [Team("T1", 45.0, -93.01)], now)
    stops = {s.building_id: s for r in plan.routes for s in r.stops}
    assert "N" in stops and stops["N"].eta <= stops["N"].deadline  # reachable -> on time
    far_esc = [e for e in plan.escalations if e.building_id == "F"]
    assert far_esc  # ~166 km away: cannot beat the deadline -> escalated to remote contact
    if "F" in stops:
        assert stops["F"].slack_h < 0  # any late visit is explicitly flagged late


def test_calibration_recovers_hidden_scale():
    f = flat_forecast(-10)
    b = Building("K", 45, -93, 80, "old_masonry", [Resident(40)], T0)
    truth = cool(b, 20, T0, f, 24, ua_scale=1.5)
    obs = [Observation("K", T0 + timedelta(hours=h), temp_at(truth, h)) for h in (6, 12)]
    c = Calibration()
    s = c.update(b, f, obs)
    assert abs(s - 1.5) <= 0.06
    assert c.scale_for("K")[1] < c.scale_for("unseen")[1]


def test_parse_temp_comment():
    assert parse_temp_comment("Checked in, /temp 13.5 resident ok") == 13.5
    assert parse_temp_comment("no reading") is None


def test_privacy_roles_hide_exact_locations():
    f = flat_forecast(-12)
    b = Building("P", 45.1234, -93.5678, 50, "leaky_flat", [Resident(80)], T0)
    ass = assess_all([b], T0 + timedelta(hours=3), f)
    assert "lat" in redact(ass, "responder")[0]
    planner = redact(ass, "planner")[0]
    assert planner["lat"] != 45.1234 and "building_id" not in planner
    assert "lat" not in redact(ass, "public")[0]


def test_haversine():
    assert abs(haversine_km(0, 0, 0, 1) - 111.19) < 0.5
