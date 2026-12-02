import bpy
import mathutils
import numpy as np
#import bmesh # Only used to get active vertex, the rest of the operations act on the mesh data directly

from . import utility_panel
from .utility_mode import restore_mode
from .utility_shape_keys import read_coordinates, write_coordinates

###########################################################################
# Main class

class MESHKIT_OT_radial_offset(bpy.types.Operator):
	bl_idname = "meshkit.radial_offset"
	bl_label = "Apply Radial Offset"
	bl_description = "Radially offset vertices, maintaining relative distances"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH' and bool(obj.data.vertices)

	@restore_mode
	def execute(self, context):
		if not context.active_object or not context.active_object.data.vertices:
			return {'CANCELLED'}
		
		# Set up local variables
		settings = context.scene.meshkit_settings
		offset = settings.radial_offset_distance
		channels = mathutils.Vector((0.0 if offset[0] == 0.0 else 1.0, 0.0 if offset[1] == 0.0 else 1.0, 0.0 if offset[2] == 0.0 else 1.0))
		
		# Begin code modified from Scriblab and Photox source on BlenderArtist https://blenderartists.org/t/move-selected-vertices-with-python-script/1303114
		mode = context.active_object.mode
		bpy.ops.object.mode_set(mode='OBJECT')
		obj = context.active_object
		selected = np.zeros(len(obj.data.vertices), dtype=np.bool_)
		obj.data.vertices.foreach_get("select", selected)
		if not selected.any():
			bpy.ops.object.mode_set(mode=mode)
			return {'CANCELLED'}
		
		# Vertex coordinates (the active shape key when the mesh has shape keys, otherwise edits are reverted from the Basis key)
		coords = read_coordinates(obj)
		
		# Get specified offset starting point position (in the object's local space)
		if settings.radial_offset_position == 'BOUNDING':
			minCo = coords[selected].min(axis=0)
			maxCo = coords[selected].max(axis=0)
			point = ((maxCo - minCo) * 0.5) + minCo
		elif settings.radial_offset_position == 'CUSTOM':
			point = np.array(settings.radial_offset_position_custom, dtype=np.float32)
		elif settings.radial_offset_position == 'CURSOR':
			# The cursor is in world space, vertices are in local space
			point = np.array(obj.matrix_world.inverted() @ context.scene.cursor.location, dtype=np.float32)
		else: # OBJECT
			point = np.zeros(3, dtype=np.float32)
		
		# Process vertices
		channel_mask = np.array(channels, dtype=np.float32)
		offset_array = np.array(offset, dtype=np.float32)
		radial = (coords[selected] - point) * channel_mask
		length = np.linalg.norm(radial, axis=1, keepdims=True)
		radial = np.divide(radial, length, out=np.zeros_like(radial), where=length > 0.0)
		coords[selected] += radial * offset_array
		write_coordinates(obj, coords)
		
		# Reset object mode to original
		bpy.ops.object.mode_set(mode=mode)
		
		# Done
		return {'FINISHED'}

###########################################################################
# UI rendering class

class MESHKIT_PT_radial_offset(bpy.types.Panel):
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_category = "Launch"
	bl_order = 31
	bl_options = {'DEFAULT_CLOSED'}
	bl_label = "Radial Offset"
	bl_idname = "MESHKIT_PT_radial_offset"
	category_preference = "radial_offset_category"

	@classmethod
	def poll(cls, context):
		return True
	
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			layout = self.layout
			layout.use_property_split = True
			layout.use_property_decorate = False # No animation
			
			layout.prop(settings, 'radial_offset_position')
			
			if settings.radial_offset_position == "CUSTOM":
				col=layout.column()
				col.prop(settings, 'radial_offset_position_custom')
			
			col=layout.column()
			col.prop(settings, 'radial_offset_distance')
			
			if context.active_object and context.active_object.type == "MESH":
				layout.operator(MESHKIT_OT_radial_offset.bl_idname)
			else:
				box = layout.box()
				box.label(text="Active object must be a mesh with selected vertices")
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit Radial Offset panel")



###########################################################################
# Registration

classes = (
	MESHKIT_OT_radial_offset,
)

# Registered from the tab category set in the extension preferences
panels = [MESHKIT_PT_radial_offset]

#keymaps = []



def register():
	for cls in classes:
		bpy.utils.register_class(cls)
	# Register panels
	utility_panel.register_panels(panels)

#	wm = bpy.context.window_manager
#	kc = wm.keyconfigs.addon
#	if kc:
#		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
#		kmi = km.keymap_items.new(MESHKIT_OT_radial_offset.bl_idname, type='Q', value='PRESS', shift=True)
#		keymaps.append((km, kmi))



def unregister():
#	for km, kmi in keymaps:
#		km.keymap_items.remove(kmi)
#	keymaps.clear()

	# Unregister panels
	utility_panel.unregister_panels(panels)

	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
