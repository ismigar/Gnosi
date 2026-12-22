from replay310ter import preserves_groups


def test_retention_rejects_lost_population_even_if_reviewer_agrees():
    assert not preserves_groups(["Els animals i els humans."], "Els humans.")
    assert preserves_groups(["Els animals i els humans."], "Los animales y los humanos.")
    assert not preserves_groups(["Les dones i els homes."], "Els homes.")


def test_coordinated_titles_survive_even_if_reviewer_approves():
    from replay310ter import covers_names

    lines = ["Les obres inclouen Aurora, Hivern i Estiu."]
    assert not covers_names(lines, "Les obres inclouen Hivern i Estiu.")
    assert not covers_names(lines, "Les obres inclouen Aurora i Hivern.")
    assert covers_names(lines, "Aurora i Hivern, a més d’Estiu.")
