import bpy
import numpy as np

from . import utility_panel
from .utility_mode import restore_mode
from .utility_shape_keys import translate_all


# ---- Helpers -----------------------------------------------------------------

def get_bbox_min_max(obj):
	"""
	Returns (min_x, max_x, min_y, max_y, min_z, max_z) from the object's local-space mesh vertices, or None for an empty mesh.
	obj.bound_box isn't used because it includes modifiers, while only the base vertices are moved.
	"""
	if obj.mode == 'EDIT':
		obj.update_from_editmode()
	vertices = obj.data.vertices
	if not vertices:
		return None
	coords = np.empty(len(vertices) * 3, dtype=np.float64)
	vertices.foreach_get("co", coords)
	coords = coords.reshape(-1, 3)
	low = coords.min(axis=0)
	high = coords.max(axis=0)
	return float(low[0]), float(high[0]), float(low[1]), float(high[1]), float(low[2]), float(high[2])


def compute_offsets(min_x, max_x, min_y, max_y, min_z, max_z, align_x, align_y, align_z):
	"""Compute (dx, dy, dz) needed to align mesh bounding box to origin according to settings."""
	# Horizontal
	if align_x == '+':
		dx = -min_x
	elif align_x == '0':
		dx = - (min_x + max_x) * 0.5
	elif align_x == '-':
		dx = -max_x
	else:
		dx = 0.0
	
	# Vertical (Y axis)
	if align_y == '+':
		dy = -min_y
	elif align_y == '0':
		dy = - (min_y + max_y) * 0.5
	elif align_y == '-':
		dy = -max_y
	else:
		dy = 0.0
	
	# Vertical (Z axis)
	if align_z == '+':
		dz = -min_z
	elif align_z == '0':
		dz = - (min_z + max_z) * 0.5
	elif align_z == '-':
		dz = -max_z
	else:
		dz = 0.0
	
	return dx, dy, dz


def translate_mesh_local(context, obj, dx, dy, dz):
	"""
	Translate all mesh vertices in local space by (dx, dy, dz).
	Handles edit/object mode safely and preserves the user's current mode.
	"""
	if obj.type != 'MESH':
		return {'CANCELLED'}
	
	# Remember mode to restore later (object mode string, not context.mode, which uses different identifiers such as EDIT_MESH)
	current_mode = obj.mode
	
	# Ensure we can edit data
	if current_mode != 'OBJECT':
		bpy.ops.object.mode_set(mode='OBJECT')
	
	try:
		# Shift all verts and every shape key (otherwise edits are reverted from the Basis key)
		translate_all(obj, (dx, dy, dz))
		
		# Update depsgraph/viewports
		obj.data.update()
	finally:
		# Restore prior mode
		if current_mode != 'OBJECT':
			try:
				bpy.ops.object.mode_set(mode=current_mode)
			except RuntimeError:
				pass
	
	return {'FINISHED'}


# ---- Operator -----------------------------------------------------------------

class MESHKIT_OT_mesh_align_origin(bpy.types.Operator):
	"""Shift active mesh geometry so its XY bounding box aligns to the object origin"""
	bl_idname = "meshkit.mesh_align_origin"
	bl_label = "Apply Alignment"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH'
	
	@restore_mode
	def execute(self, context):
		obj = context.active_object
		if not obj:
			self.report({'WARNING'}, "No active object.")
			return {'CANCELLED'}
		if obj.type != 'MESH':
			self.report({'WARNING'}, "Active object is not a mesh.")
			return {'CANCELLED'}
		
		# Get bounding box
		bounds = get_bbox_min_max(obj)
		if bounds is None:
			self.report({'WARNING'}, "Active mesh has no vertices.")
			return {'CANCELLED'}
		min_x, max_x, min_y, max_y, min_z, max_z = bounds
		
		# Compute offsets
		dx, dy, dz = compute_offsets(
			min_x, max_x, min_y, max_y, min_z, max_z,
			context.scene.meshkit_settings.mesh_align_x,
			context.scene.meshkit_settings.mesh_align_y,
			context.scene.meshkit_settings.mesh_align_z
		)
		
		# Check if mesh is already aligned
		if abs(dx) < 1e-10 and abs(dy) < 1e-10 and abs(dz) < 1e-10:
			self.report({'INFO'}, "Already aligned with the chosen settings.")
			return {'CANCELLED'}
		
		# Shift mesh
		result = translate_mesh_local(context, obj, dx, dy, dz)
		if 'FINISHED' in result:
			self.report({'INFO'}, f"Shifted geometry by ΔX={dx:.6f}, ΔY={dy:.6f}, ΔZ={dz:.6f}.")
		return result


# ---- Panel --------------------------------------------------------------------

class MESHKIT_PT_mesh_align(bpy.types.Panel):
	"""Panel for aligning geometry to origin in XY"""
	bl_idname = "MESHKIT_PT_mesh_align"
	bl_label = "Mesh Align"
	bl_space_type = 'VIEW_3D'
	bl_region_type = 'UI'
	bl_category = "Launch"
	bl_order = 34
	bl_options = {'DEFAULT_CLOSED'}
	category_preference = "mesh_align_category"

	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH'
	
	def draw(self, context):
		layout = self.layout
		scene = context.scene
		
		col = layout.column(align=True)
		row1 = col.row(align=True)
		row1.prop(context.scene.meshkit_settings, 'mesh_align_x', expand=True)
		row2 = col.row(align=True)
		row2.prop(context.scene.meshkit_settings, 'mesh_align_y', expand=True)
		row3 = col.row(align=True)
		row3.prop(context.scene.meshkit_settings, 'mesh_align_z', expand=True)
		
		col.separator()
		col.operator(MESHKIT_OT_mesh_align_origin.bl_idname, icon='PIVOT_CURSOR')
		# PIVOT_CURSOR OBJECT_ORIGIN EMPTY_AXIS ORIENTATION_CURSOR PIVOT_BOUNDBOX MOD_WIREFRAME CUBE LIGHTPROBE_SPHERE


# ---- Registration -------------------------------------------------------------

classes = (
	MESHKIT_OT_mesh_align_origin,
)

# Registered from the tab category set in the extension preferences
panels = [MESHKIT_PT_mesh_align]


def register():
	for cls in classes:
		bpy.utils.register_class(cls)
	# Register panels
	utility_panel.register_panels(panels)


def unregister():
	# Unregister panels
	utility_panel.unregister_panels(panels)
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
