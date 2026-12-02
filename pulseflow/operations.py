"""Workbench operation metadata, dispatch and numerical reproduction."""

from collections import OrderedDict
from dataclasses import dataclass

import numpy as np

from . import circuit, colour, colour_change, cover, contours, field, flow, lineaments, native_check, optical_quality, quality, reflectance, registration, render, scale, slip, texture, timing, transects
from .store import MissingRecord, hash_data, json_text
from .values import InputError, mapping, record_id, sequence


@dataclass(frozen=True)
class Operation:
    title: str
    group: str
    minimum: int
    maximum: int
    drawing: str
    handler: object
    defaults: dict
    layer: str | None
    unit: str

    def public(self):
        return {
            "title": self.title, "group": self.group, "minimum": self.minimum,
            "maximum": self.maximum, "drawing": self.drawing, "defaults": self.defaults,
            "layer": self.layer, "unit": self.unit,
        }

    def capture_ids(self, records):
        sources = sequence(records, "Selected captures", self.minimum, self.maximum)
        ids = [record_id(value, "capture") for value in sources]
        if len(set(ids)) != len(ids):
            raise InputError("Choose different captures for this comparison.")
        return ids


RULER = {"ruler_width_mm":23.75,"ruler_height_mm":14.75}
WINDOW = RULER | {"window_radius_px":9,"maximum_shift_px":6,"minimum_support":.83,
                  "minimum_correlation":.58,"minimum_peak_gap":.10,"minimum_pattern_contrast":4.0}
GRID = WINDOW | {"left_px":27,"right_px":186,"top_px":31,"bottom_px":124,"grid_stride_px":14}
SECTION = WINDOW | {"section_x_px":101,"top_px":36,"bottom_px":120,"grid_stride_px":14}
SLIP = RULER | {"mark_r":211,"mark_g":38,"mark_b":231,"station_column_px":102,
                "guide_span_left_px":80,"guide_span_right_px":123,"minimum_guide_columns":8,
                "window_radius_px":5,"maximum_shift_px":6,"minimum_common_fraction":.83,
                "minimum_correlation":.58,"minimum_peak_lead":.10,"minimum_luminance_texture_dn":4.0,
                "standoff_first_px":5.5,"standoff_last_px":17.5,"standoff_step_px":1.0,
                "shift_component_uncertainty_px":.5,"allowed_normal_slip_mm_per_s":2.5,
                "maximum_side_window_distance_mm":2.875,"maximum_tangent_gradient_mm_per_s_per_mm":6.0}


TOOLS = OrderedDict([
    ("timing-card", Operation("Photographed timing and pulse card", "Physical acquisition", 1,1,"none",
                              timing.timing_card,{},"selection","camera code")),
    ("camera-gauge", Operation("Check the four measured fixture rulers", "Physical acquisition", 1,1,"none",
                               timing.camera_gauge,RULER,"selection","mm per pixel")),
    ("pair-support", Operation("Shared original pulse-pair evidence", "Physical acquisition", 2,2,"none",
                                field.pair_support,RULER,"uncertain","original pixels")),
    ("native-vector", Operation("Read the local tracer displacement", "Station and field",2,2,"point",
                                 field.native_vector, WINDOW | {"x":69,"y":43}, "selection", "mm/s")),
    ("interface-slip", Operation("Certify slip along the fluorescent interface", "Station and field",2,2,"none",
                                 slip.interface_slip, SLIP, "selection", "mm/s")),
    ("velocity-field", Operation("Measure the fixed-station velocity field", "Station and field",2,2,"none",
                                  field.velocity_field,GRID|{"minimum_grid_fraction":.70},None,"mm/s")),
    ("channel-profile", Operation("Observed velocity profile across the channel", "Physical channel interpretation",2,2,"none",
                                   flow.channel_profile,SECTION,None,"mm/s")),
    ("section-flux", Operation("Integrate observed signed plane flux", "Physical channel interpretation",2,2,"none",
                                flow.section_flux,SECTION,None,"mm²/s")),
    ("reverse-regions", Operation("Locate coherent observed reverse flow", "Physical channel interpretation",2,2,"none",
                                   flow.reverse_regions,GRID|{"reverse_speed_floor_mm_per_s":1.0,"minimum_reverse_stations":2},"selection","mm/s")),
    ("local-rotation", Operation("Measure local planar curl", "Physical channel interpretation",2,2,"none",
                                  flow.local_rotation,GRID,None,"per second")),
    ("field-repeat", Operation("Recheck an independent photographed flow field", "Independent return",4,4,"none",
                                flow.compare_fields,GRID|{"repeat_tolerance_mm_per_s":2.0,"required_common_grid_fraction":.65},"selection","mm/s")),
    ("interface-slip-recheck", Operation("Recheck a saved interface slip ticket", "Independent return",2,2,"none",
                                         slip.interface_slip_recheck, SLIP|{"renew_result_id":""}, "selection", "mm/s")),
    ("measured-streamline", Operation("Follow a supported spatial streamline", "Measured transport",2,2,"point",
                                       circuit.streamline,GRID|{"x":68,"y":45,"path_step_px":3}, "selection","mm/s")),
    ("loop-circulation", Operation("Read circulation along an outlined route", "Measured transport",2,2,"polygon",
                                     circuit.observed_loop,GRID|{"loop_sampling_px":5}, "selection","mm²/s")),
    ("section-balance", Operation("Compare flux at two measured sections", "Measured transport",2,2,"none",
                                    flow.section_balance,SECTION|{"upstream_column_px":70,"downstream_column_px":152},
                                    "selection","mm²/s")),
    ("transect", Operation("Original transmission profile", "Inspection scan", 1, 1, "line", transects.transect,
                          {"spacing_mm": .012, "half_width_mm": .024, "blue_trace_threshold": .02, "min_change": .019}, "edge", "relative cue")),
    ("boundary-compare", Operation("Compare recorded transmission profiles", "Inspection scan", 2, 2, "line", transects.boundary_difference,
                               {"second_shift_x":0,"second_shift_y":0,"blue_trace_threshold":.02,"half_width_mm":.024}, None, "relative cue")),
    ("support", Operation("Original acquisition coverage gaps", "Inspection scan", 1, 1, "polygon", cover.survey_gap,
                         {"reliable_margin_mm":.12}, "gaps", "mm")),
    ("patch", Operation("Colour patch readings", "Photometry", 1, 1, "polygon", colour.patch_colour,
                       {"maximum_chroma":10.5}, "unusual", "L*")),
    ("neutral", Operation("Neutral-panel balance", "Photometry", 1, 1, "polygon", colour.neutral_balance,
                         {"gain_limit":1.55}, "clipping", "L*")),
    ("exposure", Operation("Broad exposure consistency", "Photometry", 1, 1, "polygon", colour.exposure_falloff,
                          {"radius":12,"limit":.18}, "shade", "relative luma")),
    ("tone", Operation("Image tone clipping", "Photometry", 1, 1, "none", render.histogram_review,
                      {"palette":"relief","low":.06,"high":.55}, None, "linear luma")),
    ("glint", Operation("Specular glint", "Photometry", 1, 1, "polygon", reflectance.glint_map,
                       {"light_limit":.65,"departure":.17,"minimum_pixels":6}, "glint", "linear luma")),
    ("shadow", Operation("Shadow interpretation", "Photometry", 1, 1, "polygon", reflectance.shadows,
                        {"reference_radius":12,"shadow_ratio":.67,"blue_change":.19}, "shade", "relative luma")),
    ("hue", Operation("Local hue departure", "Photometry", 1, 1, "polygon", reflectance.glare_gradient,
                     {"radius":4.2,"minimum":.15}, "unusual", "degrees")),
    ("registration", Operation("Repeat scan registration", "Repeat examination", 2, 2, "none", registration.registration_report,
                               {"model":"translation","shift_x":0,"shift_y":0}, None, "linear luma")),
    ("light-compare", Operation("Paired image luminance", "Repeat examination", 2, 2, "polygon", registration.paired_light,
                               {"model":"translation","shift_x":0,"shift_y":0,"delta_light":.12}, "selection", "linear luma difference")),
    ("overlay", Operation("Optical layer overlay", "Repeat examination", 2, 2, "none", registration.overlay_payload,
                         {"shift_x":0,"shift_y":0,"weight":.5}, None, "linear luma")),
    ("lab-pair", Operation("Matched photo colour change", "Repeat examination", 2, 2, "polygon", colour_change.matched_lab,
                          {"model":"translation","shift_x":0,"shift_y":0,"minimum_delta":8}, "unusual", "ΔE Lab")),
    ("texture", Operation("Surface microtexture", "Surface detail", 1, 1, "polygon", texture.surface_roughness,
                         {"radius":2.4,"rough_limit":.04}, "ripple", "local luma departure")),
    ("direction", Operation("Surface line texture direction", "Surface detail", 1, 1, "polygon", texture.surface_direction,
                           {"confidence":.61,"radius":4.5}, "ripple", "degrees")),
    ("spectrum", Operation("Surface line texture spacing spectrum", "Surface detail", 1, 1, "polygon", texture.ripple_spectrum,
                          {"minimum_cycle_pixels":4,"maximum_cycle_pixels":50}, "selection", "linear luma")),
    ("edge-density", Operation("Image edge density", "Surface detail", 1, 1, "polygon", texture.edge_density,
                              {"radius":2.5,"threshold":.07}, "edge", "local luma gradient")),
    ("scale", Operation("Measured board-scale cross-check", "Scale", 1, 1, "none", scale.scale_crosscheck,
                       {"min_coverage":.88,"relative_tolerance":.055}, "path", "linear luma")),
    ("known-area", Operation("Known-area calibration check", "Scale", 1, 1, "polygon", scale.polygon_scale,
                            {"reference_area_mm2":.55,"minimum_coverage":.75}, "selection", "linear luma")),
    ("distance", Operation("Measured plate distance", "Scale", 1, 1, "line", scale.distance_read,
                          {"spacing_mm":.012}, None, "linear luma")),
    ("edges", Operation("Connected image edges", "Surface detail", 1, 1, "polygon", lineaments.measured_edge_network,
                        {"strong_edge":.082,"near_edge":.026,"smoothing":1.2}, "edge", "luma gradient")),
    ("landmarks", Operation("Plate landmark density", "Surface detail", 1, 1, "polygon", lineaments.survey_distinctness,
                            {"footprint_px":9,"strong":.05}, "selection", "gradient interaction")),
    ("flatness", Operation("Flat target consistency", "Photometry", 1, 1, "polygon", quality.flatness_grid,
                          {"cell_px":24,"maximum_deviation":.09}, "uncertain", "linear luma")),
    ("focus", Operation("Optical focus field", "Photometry", 1, 1, "polygon", quality.focus_grid,
                       {"cell_px":32,"minimum_structure":.025}, "uncertain", "relative support")),
    ("edge-resolution", Operation("Optical edge resolution", "Photometry", 1, 1, "pair", optical_quality.inspect_edge,
                                  {"half_width_px":6.5,"minimum_contrast":.10}, "selection", "linear luma")),
    ("symmetry", Operation("Opposite-side contrast", "Photometry", 1, 1, "polygon", quality.symmetry_check,
                           {"delta_light":.065}, "uncertain", "linear luma")),
    ("contours", Operation("Luminance contour paths", "Surface detail", 1, 1, "polygon", contours.draw_contours,
                           {"smoothing":.85}, "path", "linear luma")),
    ("transport", Operation("Portable photo fidelity", "Photometry", 1, 1, "none", native_check.transport,
                           {"delta_limit":.05}, "unusual", "Lab distance")),
    ("colour-variation", Operation("Local colour variability", "Photometry", 1, 1, "polygon", native_check.contextual_colour_spread,
                                  {"averaging":3.5,"limit":5}, "unusual", "Lab chroma")),
])


def known_operation(name):
    if not isinstance(name, str) or name not in TOOLS:
        raise InputError("Choose an available measurement operation.")
    return TOOLS[name]


def prior_slip_ticket(store, workspace_id, ticket_id):
    if not ticket_id:
        raise InputError("Choose the saved interface slip ticket to renew.")
    try:
        ticket = store.find_result(record_id(ticket_id, "slip ticket"))
    except MissingRecord:
        raise InputError("The saved interface slip ticket is not available.") from None
    if ticket.workspace_id != workspace_id or ticket.operation != "interface-slip":
        raise InputError("The renewed record is not a saved interface slip ticket from this survey.")
    if not isinstance(ticket.report.get("promises"), dict):
        raise InputError("The saved ticket did not certify a slip and cannot be renewed.")
    return {"id": ticket.id, "report": ticket.report}


def compute(store, workspace_id, operation, capture_ids, parameters):
    tool = known_operation(operation)
    frame_ids = tool.capture_ids(capture_ids)
    handles = [store.find_capture(key, workspace_id) for key in frame_ids]
    frames = [store.load_frame(handle) for handle in handles]
    options = dict(tool.defaults)
    options.update(mapping(parameters, "Measurement parameters"))
    run_options = options
    if operation == "interface-slip-recheck":
        run_options = dict(options)
        run_options["prior_ticket"] = prior_slip_ticket(store, workspace_id, options.get("renew_result_id"))
        run_options["capture_ids"] = frame_ids
    if tool.maximum > 2:
        report, arrays = tool.handler(frames, run_options)
    else:
        report, arrays = tool.handler(*frames, run_options)
    if np.asarray(arrays["main"]).shape != frames[0].shape:
        raise RuntimeError("An operation returned a plane outside its reference coordinate grid.")
    report.setdefault("title", tool.title)
    eligibility = report.get("eligibility")
    if eligibility and not eligibility["eligible"]:
        report["decision"] = {"usable": False, "reason": "The saved optical evidence does not meet this operation’s measurement requirements."}
    report["unit"] = tool.unit
    report["default_layer"] = tool.layer
    source = [
        {"id": handle.id, "name": handle.measurement.name, "capture_time": handle.measurement.captured_at}
        for handle in handles
    ]
    report["captures"] = source
    return handles, options, report, arrays


def compare_planes(expected, current):
    features = []
    for name in sorted(set(expected) | set(current)):
        a = expected.get(name)
        b = current.get(name)
        if a is None or b is None or a.shape != b.shape or a.dtype != b.dtype:
            features.append({"plane": name, "match": False, "reason": "Plane dimensions, data type or name changed."})
        elif np.array_equal(a, b, equal_nan=True):
            features.append({"plane": name, "match": True, "size": list(a.shape)})
        else:
            finite = np.isfinite(a) & np.isfinite(b)
            unequal_support = np.count_nonzero(np.isfinite(a) != np.isfinite(b))
            deviation = np.abs(a[finite].astype(float) - b[finite].astype(float))
            features.append(
                {
                    "plane": name, "match": False, "max_abs_change": float(deviation.max()) if len(deviation) else None,
                    "different_support": int(unequal_support), "size": list(a.shape),
                }
            )
    return features


def reproduce(store, result):
    store.verify_result_sources(result)
    expected = store.load_result_arrays(result)
    _, _, report, arrays = compute(store, result.workspace_id, result.operation, result.captures, result.params)
    normalized = {
        key: np.asarray(value, dtype=expected[key].dtype) if key in expected else value for key, value in arrays.items()
    }
    files = compare_planes(expected, normalized)
    same_report = json_text(report) == json_text(result.report)
    return {
        "match": same_report and all(plane["match"] for plane in files),
        "report_match": same_report,
        "current_report_hash": hash_data(json_text(report).encode()),
        "stored_report_hash": hash_data(json_text(result.report).encode()),
        "compared_planes": files,
    }
