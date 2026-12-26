from f04_cruise3 import CruiseLeg

def return_legs(survey):
    for name in ("leave_board","climb_corridor","west_cruise","south_corridor","pad_corner","pad_top"):
        if survey["mesh_hits"][name]:
            raise ValueError("uncleared return leg: "+name)
        a,b,w=survey["segments_enu"][name]
        yield CruiseLeg(tuple(a),tuple(b),w[0]-.055,max(.06,w[2]-.055),name,.35,.20,.26,0.,.13)
