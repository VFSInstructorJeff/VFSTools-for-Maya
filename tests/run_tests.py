"""Headless checks for the tools that don't need Maya's window.

    "C:\\Program Files\\Autodesk\\Maya2026\\bin\\mayapy.exe" tests\\run_tests.py
"""
import ast
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["MAYA_APP_DIR"] = tempfile.mkdtemp(prefix="vfstools_tests_")     # Never touch the user's preferences
sys.dont_write_bytecode = True

MODULE = Path(__file__).resolve().parents[1] / "VFSTools"
sys.path.insert(0, str(MODULE / "scripts"))

import maya.standalone
maya.standalone.initialize()
from maya import cmds

from core import mesh
from environments.uv import core as uv_core
from rigging import (fk_all_children, fk_all_children_inverse_mirror, fk_center_selected_mirror, fk_ik_switch_node,
                     fk_ik_switch_visibility_node, fk_single, fk_single_inverse_mirror,
                     ik_all_children_inverse_mirror, ik_single, ik_single_inverse_mirror,
                     mixamo_animation_editor, mixamo_animation_removal)


def keys(node, attr):
    times = cmds.keyframe(node, query=True, attribute=attr, timeChange=True) or []
    values = cmds.keyframe(node, query=True, attribute=attr, valueChange=True) or []
    return [(round(t, 3), round(v, 3)) for t, v in zip(times, values)]


def animate(node, start=0, end=10):
    for attr, first, last in (("translateX", 1, 3), ("translateZ", 1, 5), ("rotateX", 2, 10), ("rotateY", 4, 8)):
        cmds.setKeyframe(node, attribute=attr, time=start, value=first)
        cmds.setKeyframe(node, attribute=attr, time=end, value=last)


class MayaTest(unittest.TestCase):
    def setUp(self):
        cmds.file(new=True, force=True)


class MirrorTests(MayaTest):
    def pair(self):
        source, target = cmds.circle(name="src")[0], cmds.circle(name="dst")[0]
        animate(source)
        cmds.select(source, target)

    def chain(self):
        for side in ("L", "R"):
            parent = cmds.group(empty=True, name=side + "_hip")
            cmds.parent(cmds.group(empty=True, name=side + "_knee"), parent)
        animate("L_hip")
        animate("L_knee")
        cmds.select("L_hip", "R_hip")

    def test_wrong_selection_only_warns(self):
        for tool in (fk_all_children.fk_child, fk_all_children_inverse_mirror.fk_child_inv_mirror, fk_single.fk_single,
                     fk_single_inverse_mirror.fk_single_inv_mirror, ik_single.ik_single,
                     ik_all_children_inverse_mirror.ik_child_inv_mirror, ik_single_inverse_mirror.ik_single_inv_mirror,
                     fk_center_selected_mirror.center_sel_mirror, fk_ik_switch_node.blendFKIKjointsNodeSetup,
                     fk_ik_switch_visibility_node.visNodeSetup):
            cmds.select(clear=True)
            tool()

    def test_fk_single(self):
        self.pair()
        fk_single.fk_single()
        self.assertEqual(keys("dst", "rotateX"), [(0, 2), (10, 10)])

    def test_fk_all_children(self):
        self.chain()
        fk_all_children.fk_child()
        self.assertEqual(keys("R_hip", "rotateX"), [(0, 2), (10, 10)])
        self.assertEqual(keys("R_knee", "translateZ"), [(0, 1), (10, 5)])

    def test_fk_all_children_without_children(self):
        cmds.group(empty=True, name="a")
        cmds.group(empty=True, name="b")
        animate("a")
        cmds.select("a", "b")
        fk_all_children.fk_child()
        self.assertEqual(keys("b", "rotateX"), [(0, 2), (10, 10)])

    def test_ik_single_flips(self):
        self.pair()
        ik_single.ik_single()
        self.assertEqual(keys("dst", "translateX"), [(0, -1), (10, -3)])
        self.assertEqual(keys("dst", "rotateY"), [(0, -4), (10, -8)])
        self.assertEqual(keys("dst", "rotateX"), [(0, 2), (10, 10)])

    def test_inverse_cycle(self):
        self.pair()
        fk_single_inverse_mirror.fk_single_inv_mirror()
        self.assertEqual([t for t, _ in keys("dst", "rotateX")], [-5, 5, 15, 25])

    def test_ik_inverse_flips_only_the_selected_controller(self):
        self.chain()
        ik_all_children_inverse_mirror.ik_child_inv_mirror()
        self.assertTrue(all(v < 0 for _, v in keys("R_hip", "translateX")))
        self.assertTrue(all(v > 0 for _, v in keys("R_knee", "translateX")))

    def test_center_mirror_away_from_frame_zero(self):
        cmds.circle(name="spine")
        animate("spine", 101, 111)
        cmds.select("spine")
        fk_center_selected_mirror.center_sel_mirror()
        self.assertEqual(keys("spine", "rotateX"), [(101, 2), (111, -2), (121, -10)])
        self.assertEqual(keys("spine", "translateZ"), [(101, 1), (111, -1), (121, -5)])
        self.assertEqual(keys("spine", "translateX"), [(101, 1), (111, 1), (121, 3)])


class SwitchTests(MayaTest):
    def test_blend_and_visibility(self):
        for name in ("ctrl", "fk", "ik", "result"):
            cmds.group(empty=True, name=name)
        cmds.addAttr("ctrl", longName="FKIK", minValue=0, maxValue=1, keyable=True)
        cmds.setAttr("fk.translateX", 7)
        cmds.setAttr("ik.translateX", 3)
        cmds.select("ctrl", "fk", "ik", "result")
        fk_ik_switch_node.blendFKIKjointsNodeSetup()
        cmds.select("ctrl", "fk", "ik")
        fk_ik_switch_visibility_node.visNodeSetup()
        self.assertEqual((cmds.getAttr("result.translateX"), cmds.getAttr("ik.visibility")), (3, True))
        cmds.setAttr("ctrl.FKIK", 1)
        self.assertEqual((cmds.getAttr("result.translateX"), cmds.getAttr("ik.visibility")), (7, False))


class MixamoTests(MayaTest):
    def skeleton(self, prefix=""):
        cmds.select(clear=True)
        cmds.joint(name=prefix + "Hips")
        cmds.joint(name=prefix + "Spine", position=(0, 5, 0))
        animate(prefix + "Hips")
        cmds.select(prefix + "Hips")

    def test_round_trip_with_another_skeleton_in_the_scene(self):
        cmds.select(clear=True)
        cmds.joint(name="Another_skeleton")
        self.skeleton()
        before = keys("Hips", "rotateX")
        mixamo_animation_editor.fk_controller_builder()
        self.assertEqual(len(cmds.ls("*_ctl")), 2)
        mixamo_animation_removal.fk_controller_deconstructor()
        self.assertEqual(cmds.ls("*_ctl", "*Offset"), [])
        self.assertEqual(keys("Hips", "rotateX"), before)

    def test_single_joint(self):
        cmds.select(clear=True)
        cmds.joint(name="Hips")
        mixamo_animation_editor.fk_controller_builder()
        self.assertTrue(cmds.objExists("Hips_ctl"))

    def test_namespace_is_removed_on_every_run(self):
        for _ in range(2):
            cmds.file(new=True, force=True)
            cmds.namespace(add="mixamorig")
            self.skeleton("mixamorig:")
            mixamo_animation_editor.fk_controller_builder()
            self.assertTrue(cmds.objExists("Hips_ctl"))


class MeshTests(MayaTest):
    def center(self, node):
        box = cmds.exactWorldBoundingBox(node)
        return [round((box[i] + box[i + 3]) / 2, 3) for i in range(3)]

    def test_names(self):
        self.assertEqual(mesh.combined_name(["wall_geo", "floor_geo"]), "wall_floor_geo")
        self.assertEqual(mesh.combined_name(["a", "b"]), "a_b")
        self.assertEqual(mesh.separated_names("wall_floor_geo", 2), ["wall_geo", "floor_geo"])
        self.assertEqual(mesh.separated_names("a_b_c_geo", 2), ["a_geo", "b_geo"])
        self.assertEqual(mesh.separated_names("rock", 2), ["rock_01", "rock_02"])

    def test_round_trip_under_a_moved_group(self):
        cmds.polyCube(name="wall_geo")
        cmds.polyCube(name="floor_geo")
        cmds.move(5, 0, 0, "floor_geo")
        cmds.group("wall_geo", "floor_geo", name="room")
        cmds.move(0, 10, 0, "room")
        cmds.select("wall_geo", "floor_geo")
        self.assertEqual(mesh.combine(), "wall_floor_geo")
        self.assertEqual(cmds.listRelatives("wall_floor_geo", parent=True), ["room"])
        self.assertEqual(self.center("wall_floor_geo"), [2.5, 10, 0])

        self.assertEqual(sorted(mesh.separate()), ["floor_geo", "wall_geo"])
        self.assertEqual(self.center("floor_geo"), [5, 10, 0])
        self.assertEqual(sorted(cmds.listRelatives("room", children=True)), ["floor_geo", "wall_geo"])

    def test_more_pieces_than_name_parts(self):
        cubes = [cmds.polyCube()[0] for _ in range(3)]
        cmds.select(cmds.polyUnite(cubes, name="rock", constructionHistory=False)[0])
        self.assertEqual(sorted(mesh.separate()), ["rock_01", "rock_02", "rock_03"])
        self.assertFalse(cmds.objExists("rock"))

    def test_nothing_to_do(self):
        cmds.select(clear=True)
        self.assertIsNone(mesh.combine())
        self.assertEqual(mesh.separate(), [])
        cmds.polyCube(name="box")
        self.assertEqual(mesh.separate(), [])

    def test_uv_get_objects_has_no_duplicates(self):
        self.assertEqual(uv_core.get_objects(["a.f[0]", "a.f[1]", "b"]), ["a", "b"])


class ShelfTests(unittest.TestCase):
    """Python shelf buttons must parse, and must not rely on a `cmds` that happens to be lying around."""

    def test_python_buttons(self):
        string = r'"((?:[^"\\]|\\.)*)"'
        buttons = 0
        for shelf in sorted((MODULE / "shelves").glob("shelf_*.mel")):
            text = shelf.read_text(encoding="utf-8")
            for command in re.findall(r'-command ' + string + r'\s*-sourceType "python"', text):
                code = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), command)
                with self.subTest(shelf=shelf.name, code=code[:60]):
                    names = {n.id for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Name)}
                    if "cmds" in names:
                        self.assertRegex(code, r"(from maya import cmds|import maya\.cmds as cmds)")
                buttons += 1
        self.assertGreater(buttons, 20)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    sys.stdout.flush()
    sys.stderr.flush()
    maya.standalone.uninitialize()
    sys.exit(not result.wasSuccessful())
