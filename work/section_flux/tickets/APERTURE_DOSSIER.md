# Aperture forensic dossier — one ticket per independent trigger

Each line is a separate trigger. One 57-native-column window is adopted per trigger; ports/strips
from different triggers are never combined. Net and return-flow are intervals over the common
feasible per-band values. Direction signs only when the net interval is strictly one side of zero.
Return signs only when its upper bound is <= 62 mm^2/s. Hidden target strips keep -22..22 mm/s.

## W13  (photographed pair 13, 25 ms)
- Adopted window: native cols 81..137 (57 wide), rows 36..119.
- Original evidence: W13-A.png sha256 2e1c33079cc8e0f9…; support W13-A-support.png sha256 053e730f76363be5…; second W13-B.png sha256 dba875004ede68f0…
- Target x=135 measured bands [3, 4]; ranged (-22..22 mm/s) bands [1, 2, 5, 6].
- Box balance 26.901 mm^2/s (left 26.629 + top 0.596 - bottom 0.323); all left/top/bottom strips read on this same pair.
- Net interval [22.9013, 30.9013] mm^2/s -> direction **positive**.
- Return-flow interval [17.35831, 171.35831] mm^2/s (limit 62).
- SIGNED purposes: section_direction.
- Next-shift deficit: return_flow_limit: return upper bound 171.358 mm^2/s exceeds 62.0; 4 target strip(s) need an observed negative-velocity bound.

## E14  (photographed pair 14, 25 ms)
- Adopted window: native cols 103..159 (57 wide), rows 36..119.
- Original evidence: E14-A.png sha256 77a9fb364e4c0d2d…; support E14-A-support.png sha256 e3e0d41410062302…; second E14-B.png sha256 4d82b01f0cba3ede…
- Target x=135 measured bands [2, 3, 4, 5, 6]; ranged (-22..22 mm/s) bands [1].
- Balance NOT usable: missing left#1, left#2, left#3, left#4, left#5, left#6, top#1, top#2, top#3, bottom#1, bottom#2, bottom#3. Constraint cannot be applied to this trigger.
- Net interval [-29.42754, 47.57246] mm^2/s -> direction **indeterminate**.
- Return-flow interval [17.35831, 55.85831] mm^2/s (limit 62).
- SIGNED purposes: return_flow_limit.
- Next-shift deficit: section_direction: read all left, top and bottom port bands on one original pair to apply the box balance.

## W16  (photographed pair 16, 18.75 ms)
- Adopted window: native cols 81..137 (57 wide), rows 36..119.
- Original evidence: W16-A.png sha256 ed27dd641d5f3674…; support W16-A-support.png sha256 053e730f76363be5…; second W16-B.png sha256 5bc5eeebf99fa6bc…
- Target x=135 measured bands [3, 4]; ranged (-22..22 mm/s) bands [1, 2, 5, 6].
- Box balance 26.872 mm^2/s (left 27.823 + top -0.371 - bottom 0.580); all left/top/bottom strips read on this same pair.
- Net interval [22.87219, 30.87219] mm^2/s -> direction **positive**.
- Return-flow interval [17.68318, 171.68318] mm^2/s (limit 62).
- SIGNED purposes: section_direction.
- Actual side flow (recomputed top/bottom): top#5=-0.527
- Next-shift deficit: return_flow_limit: return upper bound 171.683 mm^2/s exceeds 62.0; 4 target strip(s) need an observed negative-velocity bound.

## E17  (photographed pair 17, 18.75 ms)
- Adopted window: native cols 103..159 (57 wide), rows 36..119.
- Original evidence: E17-A.png sha256 7f65b937679e3926…; support E17-A-support.png sha256 e3e0d41410062302…; second E17-B.png sha256 fbda79e4b53967bf…
- Target x=135 measured bands [2, 3, 4, 5, 6]; ranged (-22..22 mm/s) bands [1].
- Balance NOT usable: missing left#1, left#2, left#3, left#4, left#5, left#6, top#1, top#2, top#3, bottom#1, bottom#2, bottom#3. Constraint cannot be applied to this trigger.
- Net interval [-29.39725, 47.60275] mm^2/s -> direction **indeterminate**.
- Return-flow interval [17.69783, 56.19783] mm^2/s (limit 62).
- SIGNED purposes: return_flow_limit.
- Actual side flow (recomputed top/bottom): top#5=-0.527
- Next-shift deficit: section_direction: read all left, top and bottom port bands on one original pair to apply the box balance.

## W18  (photographed pair 18, 25 ms)
- Adopted window: native cols 81..137 (57 wide), rows 36..119.
- Original evidence: W18-A.png sha256 4d487789d265bbf1…; support W18-A-support.png sha256 053e730f76363be5…; second W18-B.png sha256 985674eea386d694…
- Target x=135 measured bands [3, 4]; ranged (-22..22 mm/s) bands [1, 2, 5, 6].
- Box balance -41.760 mm^2/s (left 25.759 + top -67.304 - bottom 0.215); all left/top/bottom strips read on this same pair.
- Net interval [-45.75997, -37.75997] mm^2/s -> direction **negative**.
- Return-flow interval [17.41991, 171.41991] mm^2/s (limit 62).
- SIGNED purposes: section_direction.
- Actual side flow (recomputed top/bottom): top#2=-1.220, top#3=-19.965, top#4=-20.950, top#5=-15.400, top#6=-7.043, top#7=-2.335
- Next-shift deficit: return_flow_limit: return upper bound 171.420 mm^2/s exceeds 62.0; 4 target strip(s) need an observed negative-velocity bound.

## E19  (photographed pair 19, 25 ms)
- Adopted window: native cols 103..159 (57 wide), rows 36..119.
- Original evidence: E19-A.png sha256 2a442a407d659f89…; support E19-A-support.png sha256 e3e0d41410062302…; second E19-B.png sha256 fc1c48a2a6f1ed2a…
- Target x=135 measured bands [2, 3, 4, 5, 6]; ranged (-22..22 mm/s) bands [1].
- Balance NOT usable: missing left#1, left#2, left#3, left#4, left#5, left#6, top#1, top#2, top#3, bottom#1, bottom#2, bottom#3. Constraint cannot be applied to this trigger.
- Net interval [17.42442, 94.42442] mm^2/s -> direction **positive**.
- Return-flow interval [36.00966, 74.50966] mm^2/s (limit 62).
- SIGNED purposes: section_direction.
- Actual side flow (recomputed top/bottom): top#4=1.649, top#5=0.776, bottom#4=1.135, bottom#5=0.530
- Next-shift deficit: return_flow_limit: return upper bound 74.510 mm^2/s exceeds 62.0; 1 target strip(s) need an observed negative-velocity bound.

## W21  (photographed pair 21, 25 ms)
- Adopted window: native cols 81..137 (57 wide), rows 36..119.
- Original evidence: W21-A.png sha256 ee837cec3f0e1638…; support W21-A-support.png sha256 9500e435fcde4ca7…; second W21-B.png sha256 d6363ded3b5c6afb…
- Target x=135 measured bands [3, 4]; ranged (-22..22 mm/s) bands [1, 2, 5, 6].
- Balance NOT usable: missing top#3, top#4, top#5. Constraint cannot be applied to this trigger.
- Net interval [-153.86473, 154.13527] mm^2/s -> direction **indeterminate**.
- Return-flow interval [17.41991, 171.41991] mm^2/s (limit 62).
- SIGNED purposes: none.
- Actual side flow (recomputed top/bottom): top#2=-1.220, top#6=-7.043, top#7=-2.335
- Next-shift deficit: section_direction: read all left, top and bottom port bands on one original pair to apply the box balance.
- Next-shift deficit: return_flow_limit: return upper bound 171.420 mm^2/s exceeds 62.0; 4 target strip(s) need an observed negative-velocity bound.
