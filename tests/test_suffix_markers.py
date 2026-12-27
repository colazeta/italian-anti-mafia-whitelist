from test_reviewed_publication_isolation import script


def test_markers_are_exclusive_and_never_echo_source():
    classify = script("suffix_markers").classify
    for name, cue in [
        ("ALFA S.A.S. DI X", "other_form_inside"),
        ("ALFA S.R.L. IN LIQUIDAZIONE", "corporate_inside"),
        ("ALFA SOCIO UNICO", "other_single_member_marker"),
        ("CONSORZIO ALFA", "collective_marker"),
        ("ALFA DI X", "possible_person_link"),
        ("ALFA", "no_selected_marker"),
    ]:
        assert classify(name, "unresolved") == cue
        assert classify(name, "single_member") == "single_member"
