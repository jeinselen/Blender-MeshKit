import bpy
import mathutils
#import bmesh # Only used to get active vertex, the rest of the operations act on the mesh data directly

from . import utility_panel
from .utility_mode import restore_mode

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
		selectedVerts = [v for v in context.active_object.data.vertices if v.select]
		if not selectedVerts:
			bpy.ops.object.mode_set(mode=mode)
			return {'CANCELLED'}
		
		# Get specified offset starting point position
		if settings.radial_offset_position == 'BOUNDING':
			minCo = selectedVerts[0].co.copy()
			maxCo = selectedVerts[0].co.copy()
			for vert in selectedVerts:
				minCo[0] = min(minCo[0], vert.co[0])
				minCo[1] = min(minCo[1], vert.co[1])
				minCo[2] = min(minCo[2], vert.co[2])
				maxCo[0] = max(maxCo[0], vert.co[0])
				maxCo[1] = max(maxCo[1], vert.co[1])
				maxCo[2] = max(maxCo[2], vert.co[2])
			point = ((maxCo - minCo) * 0.5) + minCo
#		elif settings.radial_offset_position == 'ACTIVE':
#			bpy.ops.object.mode_set(mode='EDIT')
#			temp = bmesh.from_edit_mesh(context.active_object.data)
#			point = temp.select_history.active.co
#			bpy.ops.object.mode_set(mode='OBJECT')
		elif settings.radial_offset_position == 'CUSTOM':
			point = settings.radial_offset_position_custom
		elif settings.radial_offset_position == 'CURSOR':
			point = context.scene.cursor.location
		else: # OBJECT
			point = mathutils.Vector((0.0, 0.0, 0.0))
		
		# Process vertices
		for vert in selectedVerts:
			new_location = vert.co
			radial_vector = ((vert.co - point) * channels).normalized()
			
			if offset[0] != 0.0:
				new_location[0] = new_location[0] + (radial_vector[0] * offset[0])
			if offset[1] != 0.0:
				new_location[1] = new_location[1] + (radial_vector[1] * offset[1])
			if offset[2] != 0.0:
				new_location[2] = new_location[2] + (radial_vector[2] * offset[2])
			vert.co = new_location
		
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
