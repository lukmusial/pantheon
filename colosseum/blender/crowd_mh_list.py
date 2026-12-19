"""Who the audience's figures are (blender/crowd_mh_cast.py makes the bodies, blender/crowd_mh.py poses and dresses
them). Classes as AColosseumCrowd::ClassFor: senator, eques (knight), togate (citizen in the toga), tunic, cloak
(the poor in dark cloaks), woman, roof (standing room). The roof's figures must come last.

Per figure:
    sex, years            "m" or "f"; age in years (MakeHuman's age slider is set from it)
    muscle, weight, height, proportions, cup, firm   MakeHuman's macro sliders (0-1, 0.5 the middle)
    seed, character       the face: every face modifier at random from the seed; character widens the range
    skin                  the skin texture (assets/crowd/mh/src/skins; toned per seat in the engine)
    hair, beard, brows, lashes, eyes   assets/crowd/mh/src (hair, clothes, eyebrows, eyelashes, eyes/materials)
    dress                 what blender/crowd_mh.py puts on: tunic (stripe: "broad", "narrow" or none; length to
                          the knee or the calf), toga, stola, palla ("head" or "shoulders"), cloak, hood; shoes
    rest, cheer           the pose seated (the roof's: standing) and standing to cheer: names of crowd_mh.POSES
    gaze                  where the eyes look, degrees from straight ahead: (to the figure's left, up)
    size                  scale of the whole figure (on top of the per-seat size)

The shares of beards, hair and ages are our choice for a crowd of about 130 AD: many grown men bearded as
Hadrian was, the young and the old more often shaven or grey; women's hair parted and drawn back into a knot,
half of them with the palla over the head.
"""

CAST = []


def fig(cls, sex, years, seed, **more):
    e = dict(cls=cls, sex=sex, years=years, seed=seed, brows="eyebrow001", lashes="eyelashes02", eyes="brown",
             gaze=(0.0, -6.0), size=1.0)
    e.update(more)
    CAST.append(e)


TOGA = lambda stripe, shoes: dict(tunic=dict(stripe=stripe, length="knee"), toga=True, shoes=shoes)     # noqa: E731
TUNIC = lambda length="knee", shoes="pale": dict(tunic=dict(stripe=None, length=length), shoes=shoes)    # noqa: E731

# senators on the podium: older men, broad stripe, red shoes
fig("senator", "m", 62, 101, skin="old_caucasian_male", hair="short02", beard="grinsegold_beard_sigmund_wip", brows="eyebrow009",
    weight=0.62, muscle=0.40, dress=TOGA("broad", "red"), rest=["hand_thigh_r", "hold_l", "head_l"], cheer=["clap"], gaze=(14, -10))
fig("senator", "m", 50, 102, skin="middleage_caucasian_male", hair="short01", beard="grinsegold_full_beard", brows="eyebrow003",
    weight=0.55, muscle=0.5, height=0.55, dress=TOGA("broad", "red"), rest=["chin_r", "lean", "head_r"], cheer=["high_r", "hold_l"], gaze=(-20, -4))
fig("senator", "m", 70, 103, skin="old_asian_male", hair="short04", brows="eyebrow006", weight=0.42, muscle=0.35, height=0.45,
    dress=TOGA("broad", "red"), rest=["hand_thigh_r", "hold_l", "nod"], cheer=["fist_r", "hold_l"], gaze=(0, -14))
# knights: narrow stripe, black shoes
fig("eques", "m", 38, 111, skin="middleage_caucasian_male", hair="short02", beard="grinsegold_full_beard", brows="eyebrow011",
    weight=0.5, muscle=0.6, dress=TOGA("narrow", "black"), rest=["hand_thigh_r", "hold_l", "side_l", "head_l"], cheer=["cheer_r", "cheer_l"], gaze=(22, -2))
fig("eques", "m", 27, 112, skin="young_caucasian_male", hair="afro01", brows="eyebrow002", weight=0.45, muscle=0.62,
    dress=TOGA("narrow", "black"), rest=["point_r", "hold_l", "lean"], cheer=["fist_r", "hold_l"], gaze=(-6, -8))
fig("eques", "m", 46, 113, skin="middleage_asian_male", hair="culturalibre_hair_02", beard="grinsegold_beard_sigmund_wip", brows="eyebrow005",
    weight=0.68, muscle=0.45, dress=TOGA("narrow", "black"), rest=["hand_thigh_r", "hold_l", "head_r"], cheer=["high_r", "hold_l"], gaze=(-24, -6))
fig("eques", "m", 33, 114, skin="young_caucasian_male2", hair="short01", beard="culturalibre_faun_beard", brows="eyebrow008",
    weight=0.4, muscle=0.55, height=0.6, dress=TOGA("narrow", "black"), rest=["chin_r", "hold_l"], cheer=["clap"], gaze=(8, -12))
fig("eques", "m", 55, 115, skin="old_caucasian_male", hair="short01", beard="grinsegold_full_beard", brows="eyebrow012",
    weight=0.58, muscle=0.42, dress=TOGA("narrow", "black"), rest=["hand_thigh_r", "hold_l", "side_r", "head_r"], cheer=["cheer_r", "hold_l"], gaze=(-16, -3))
fig("eques", "m", 22, 116, skin="young_asian_male", hair="short02", brows="eyebrow004", weight=0.38, muscle=0.5, height=0.52,
    dress=TOGA("narrow", "black"), rest=["hand_thigh_r", "hold_l", "head_l"], cheer=["high_r", "high_l"], gaze=(18, -9))
# citizens in the toga
fig("togate", "m", 42, 121, skin="middleage_caucasian_male", hair="short02", beard="grinsegold_full_beard", brows="eyebrow007",
    weight=0.6, muscle=0.5, dress=TOGA(None, "brown"), rest=["hand_thigh_r", "hold_l", "side_r", "head_r"], cheer=["half_r", "half_l"], gaze=(-12, -7))
fig("togate", "m", 30, 122, skin="young_caucasian_male", hair="short01", brows="eyebrow010", weight=0.45, muscle=0.58,
    dress=TOGA(None, "brown"), rest=["chin_r", "hold_l", "head_l"], cheer=["high_l", "rest_r"], gaze=(10, -4))
fig("togate", "m", 58, 123, skin="old_caucasian_male", hair="short02", beard="grinsegold_beard_sigmund_wip", brows="eyebrow009",
    weight=0.72, muscle=0.35, height=0.42, dress=TOGA(None, "brown"), rest=["hand_thigh_r", "hold_l", "nod"], cheer=["fist_r", "hold_l"], gaze=(0, -16))
fig("togate", "m", 36, 124, skin="middleage_asian_male", hair="afro01", beard="culturalibre_faun_beard", brows="eyebrow001",
    weight=0.5, muscle=0.5, dress=TOGA(None, "brown"), rest=["point_r", "hold_l", "lean", "head_r"], cheer=["cheer_r", "cheer_l"], gaze=(-20, -2))
fig("togate", "m", 19, 125, skin="young_caucasian_male2", hair="culturalibre_hair_02", brows="eyebrow002", weight=0.36, muscle=0.45, height=0.5,
    dress=TOGA(None, "brown"), rest=["hand_thigh_r", "hold_l", "head_l"], cheer=["clap"], gaze=(16, -6))
# men in the tunic
fig("tunic", "m", 34, 131, skin="middleage_caucasian_male", hair="short02", beard="grinsegold_full_beard", brows="eyebrow011",
    weight=0.55, muscle=0.75, dress=TUNIC(), rest=["knee_r", "knee_l", "lean", "head_l"], cheer=["cheer_r", "cheer_l"], gaze=(14, -8))
fig("tunic", "m", 24, 132, skin="young_caucasian_male", hair="culturalibre_hair_02", brows="eyebrow004", weight=0.42, muscle=0.62,
    dress=TUNIC(), rest=["lap_r", "lap_l", "side_l", "head_r"], cheer=["clap"], gaze=(-18, -5))
fig("tunic", "m", 63, 133, skin="old_caucasian_male", hair="short04", beard="elvs_scruffy_beard1", brows="eyebrow006", weight=0.4, muscle=0.4,
    height=0.42, dress=TUNIC("calf", "brown"), rest=["lap_r", "knee_l", "nod"], cheer=["high_r", "hold_l"], gaze=(0, -15))
fig("tunic", "m", 44, 134, skin="middleage_asian_male", hair="short01", beard="grinsegold_beard_sigmund_wip", brows="eyebrow012",
    weight=0.82, muscle=0.5, dress=TUNIC(), rest=["lap_r", "lap_l", "head_l"], cheer=["fist_r", "rest_l"], gaze=(20, -3))
fig("tunic", "m", 17, 135, skin="young_asian_male", hair="afro01", brows="eyebrow002", weight=0.32, muscle=0.5, height=0.45,
    dress=TUNIC(), rest=["knee_r", "lap_l", "lean", "head_r"], cheer=["high_r", "high_l"], gaze=(-10, -10))
fig("tunic", "m", 29, 136, skin="young_caucasian_male2", hair="culturalibre_hair_02", beard="culturalibre_faun_beard", brows="eyebrow007",
    weight=0.5, muscle=0.7, height=0.58, dress=TUNIC(), rest=["lap_r", "lap_l", "side_r"], cheer=["half_r", "half_l"], gaze=(8, -6))
# the poor in dark cloaks
fig("cloak", "m", 48, 141, skin="middleage_caucasian_male", hair="short01", beard="grinsegold_full_beard", brows="eyebrow003",
    weight=0.45, muscle=0.55, dress=dict(TUNIC(), cloak=True), rest=["lap_r", "lap_l", "lean", "head_l"], cheer=["half_r", "rest_l"], gaze=(12, -9))
fig("cloak", "m", 31, 142, skin="young_caucasian_male", hair="short02", beard="culturalibre_faun_beard", brows="eyebrow010", weight=0.4,
    muscle=0.6, dress=dict(TUNIC(), cloak=True, hood=True), rest=["lap_r", "lap_l", "side_r", "head_r"], cheer=["half_l", "rest_r"], gaze=(-14, -5))
fig("cloak", "m", 66, 143, skin="old_asian_male", hair="short01", beard="elvs_scruffy_beard1", brows="eyebrow009", weight=0.36, muscle=0.35,
    height=0.4, dress=dict(TUNIC("calf", "brown"), cloak=True, hood=True), rest=["lap_r", "lap_l", "nod"], cheer=["fist_r", "rest_l"], gaze=(0, -18))
fig("cloak", "m", 20, 144, skin="young_asian_male", hair="short01", brows="eyebrow005", weight=0.35, muscle=0.5,
    dress=dict(TUNIC(), cloak=True), rest=["knee_r", "knee_l", "head_l"], cheer=["cheer_r", "cheer_l"], gaze=(22, -6))
# women in stola and palla, in the wooden gallery
W_ = dict(stola=True, shoes="pale")
fig("woman", "f", 24, 151, skin="young_caucasian_female", hair="rehmanpolanski_hair_bun_brown", brows="eyebrow012", lashes="eyelashes04",
    weight=0.45, cup=0.55, dress=dict(W_, palla="head"), rest=["lap_r", "lap_l", "head_l"], cheer=["clap"], gaze=(18, -8), size=0.96)
fig("woman", "f", 35, 152, skin="middleage_caucasian_female", hair="braid01", brows="eyebrow010", lashes="eyelashes03",
    weight=0.55, cup=0.6, dress=dict(W_, palla="shoulders"), rest=["lap_r", "lap_l", "side_l", "head_r"], cheer=["high_r", "hold_l"], gaze=(-16, -4))
fig("woman", "f", 52, 153, skin="old_caucasian_female", hair="rehmanpolanski_hair_bun_brown", brows="eyebrow006", lashes="eyelashes02",
    weight=0.62, cup=0.55, firm=0.3, dress=dict(W_, palla="head"), rest=["lap_r", "lap_l", "nod"], cheer=["half_r", "half_l"], gaze=(4, -14), size=0.95)
fig("woman", "f", 19, 154, skin="young_asian_female", hair="braid01", brows="eyebrow002", lashes="eyelashes04", weight=0.38, cup=0.45,
    dress=dict(W_, palla="shoulders"), rest=["knee_r", "lap_l", "lean", "head_l"], cheer=["cheer_l", "rest_r"], gaze=(20, -2), size=0.94)
fig("woman", "f", 44, 155, skin="middleage_asian_female", hair="rehmanpolanski_hair_bun_brown", brows="eyebrow011", lashes="eyelashes03",
    weight=0.5, cup=0.5, dress=dict(W_, palla="head"), rest=["lap_r", "lap_l", "side_r", "head_r"], cheer=["clap"], gaze=(-22, -6))
fig("woman", "f", 67, 156, skin="old_asian_female", hair="rehmanpolanski_hair_bun_brown", brows="eyebrow009", lashes="eyelashes01",
    weight=0.66, cup=0.5, firm=0.2, height=0.4, dress=dict(W_, palla="head"), rest=["lap_r", "lap_l", "nod"], cheer=["high_r", "hold_l"], gaze=(0, -12), size=0.93)
fig("woman", "f", 29, 157, skin="young_caucasian_female2", hair="braid01", brows="eyebrow003", lashes="eyelashes04",
    weight=0.42, cup=0.6, dress=dict(W_, palla="shoulders"), rest=["chin_r", "lap_l", "head_l"], cheer=["half_r", "half_l"], gaze=(12, -6))
fig("woman", "f", 38, 158, skin="middleage_caucasian_female", hair="braid01", brows="eyebrow008", lashes="eyelashes02", weight=0.58,
    cup=0.65, dress=dict(W_, palla="head"), rest=["lap_r", "lap_l", "lean", "head_r"], cheer=["cheer_r", "rest_l"], gaze=(-10, -9), size=0.97)
fig("woman", "f", 16, 159, skin="young_caucasian_female", hair="rehmanpolanski_hair_bun_brown", brows="eyebrow004", lashes="eyelashes04",
    weight=0.36, cup=0.4, height=0.42, dress=dict(W_, palla="shoulders"), rest=["lap_r", "lap_l", "side_l", "head_l"], cheer=["clap"], gaze=(24, -4), size=0.92)
fig("woman", "f", 58, 160, skin="old_caucasian_female", hair="braid01", brows="eyebrow005", lashes="eyelashes01", weight=0.48, cup=0.5,
    firm=0.25, dress=dict(W_, palla="head"), rest=["hand_thigh_r", "lap_l", "head_r"], cheer=["fist_r", "hold_l"], gaze=(-18, -10), size=0.95)
# standing room on the gallery's roof: both states stand
fig("roof", "m", 26, 171, skin="young_caucasian_male", hair="short02", brows="eyebrow011", weight=0.45, muscle=0.6, dress=TUNIC(),
    rest=["rest_r", "rest_l", "head_l"], cheer=["cheer_r", "cheer_l"], gaze=(16, 4))
fig("roof", "m", 41, 172, skin="middleage_caucasian_male", hair="short02", beard="grinsegold_full_beard", brows="eyebrow007",
    weight=0.55, muscle=0.55, dress=dict(TUNIC(), cloak=True), rest=["rest_r", "rest_l", "head_r"], cheer=["clap"], gaze=(-12, 2))
