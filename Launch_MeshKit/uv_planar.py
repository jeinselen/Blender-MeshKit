import bpy
import bmesh
from mathutils import Vector

from . import utility_panel
from .utility_mode import restore_mode

###########################################################################
# Main class

class MESHKIT_OT_uv_planar_project(bpy.types.Operator):
	bl_idname = "meshkit.uv_planar_project"
	bl_label = "Set UV Map"
	bl_description = "Numerical planar projection of 3D meshes into UV space"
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
		axis = settings.uv_planar_axis
		world = True if settings.uv_planar_space == "W" else False
		rotation = settings.uv_planar_rotation
		flip = float(settings.uv_planar_flip)
		align = float(settings.uv_planar_align)
		centre = settings.uv_planar_centre
		
		# Prevent divide by zero errors (files saved before the size minimum existed can still hold zero or negative values)
		size = [value if value > 0.0 else 1.0 for value in settings.uv_planar_size]
		if size != list(settings.uv_planar_size):
			settings.uv_planar_size = size
		
		# Save current mode
		mode = context.active_object.mode
		# Switch to edit mode
		bpy.ops.object.mode_set(mode='EDIT')
		
		# Get object
		obj = context.active_object
		mat = obj.matrix_world
		bm = bmesh.from_edit_mesh(obj.data)
		# Get UV map
		uv_layer = bm.loops.layers.uv.verify()
		
		# Loop through faces
		U = 0.0
		V = 0.0
		for f in bm.faces:
			if f.select:
				for l in f.loops:
					# Process input coordinates
					# Use copy() to prevent changes to the source vertex coordinates
					pos = l.vert.co.copy()
					
					# Convert to world space if enabled
					if world:
						pos = mat @ pos
					
					pos[0] = (pos[0] - centre[0]) / size[0]
					pos[1] = (pos[1] - centre[1]) / size[1]
					pos[2] = (pos[2] - centre[2]) / size[2]
					
					# Projection Axis
					if axis == "X":
						U = pos[1]
						V = pos[2]
					elif axis == "Y":
						U = pos[0]
						V = pos[2]
					else: # axis == "Z"
						U = pos[0]
						V = pos[1]
					
					# Projection Rotation
					if "YX" in rotation:
						U, V = V, U
						U *= -1.0
					if "-" in rotation:
						U *= -1.0
						V *= -1.0
					
					# Projection Flip
					U *= flip
					
					# Set UV map values with image centre or zero point alignment
					l[uv_layer].uv = (U + align, V + align)
		
		# Update mesh
		bmesh.update_edit_mesh(obj.data)
		
		# Reset object mode to original
		bpy.ops.object.mode_set(mode=mode)
		
		# Done
		return {'FINISHED'}

class MESHKIT_OT_uv_planar_load_selection(bpy.types.Operator):
	bl_idname = "meshkit.uv_planar_load_selection"
	bl_label = "Load Selection Settings"
	bl_description = "Set the Centre and Size variables to the bounding box of the selected geometry"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH' and bool(obj.data.vertices)

	@restore_mode
	def execute(self, context):
		if not context.active_object or not context.active_object.data.vertices:
			return {'CANCELLED'}
		
		settings = context.scene.meshkit_settings

		# Save current mode
		mode = context.active_object.mode
		# Switch to edit mode
		bpy.ops.object.mode_set(mode='EDIT')
		
		# Get object data
		obj = context.active_object
		mat = obj.matrix_world
		mesh = bmesh.from_edit_mesh(obj.data)
		
		# Vertices are converted before the bounds are measured, since rotated or mirrored objects don't keep their corners in world space
		world = settings.uv_planar_space == "W"
		
		# Loop through selected vertices and find the minimum/maximum positions
		min_co = Vector((float("inf"), float("inf"), float("inf")))
		max_co = Vector((float("-inf"), float("-inf"), float("-inf")))
		for vert in mesh.verts:
			if vert.select:
				co = mat @ vert.co if world else vert.co
				min_co.x = min(min_co.x, co.x)
				min_co.y = min(min_co.y, co.y)
				min_co.z = min(min_co.z, co.z)
				max_co.x = max(max_co.x, co.x)
				max_co.y = max(max_co.y, co.y)
				max_co.z = max(max_co.z, co.z)
		
		if min_co.x == float("inf"):
			self.report({'WARNING'}, "No vertices selected")
			return {'CANCELLED'}
		
		# Calculate bounding box and centre point
		centr = (min_co + max_co) * 0.5
		max_co = max_co - min_co
		
		# Prevent zero scale entries
		if max_co.x == 0:
			max_co.x = 1.0
		if max_co.y == 0:
			max_co.y = 1.0
		if max_co.z == 0:
			max_co.z = 1.0
		
		# Set local variables
		settings.uv_planar_centre = centr
		settings.uv_planar_size = max_co
		
		# Reset object mode to original
		bpy.ops.object.mode_set(mode=mode)
		
		# Done
		return {'FINISHED'}

###########################################################################
# UI rendering classes

class MESHKIT_PT_uv_planar(bpy.types.Panel):
	bl_idname = "MESHKIT_PT_uv_planar"
	bl_label = "Planar UV"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_category = "Launch"
	bl_order = 36
	bl_options = {'DEFAULT_CLOSED'}
	category_preference = "uv_planar_category"

	@classmethod
	def poll(cls, context):
		return True
	
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			layout = self.layout
			layout.use_property_split = True
			layout.use_property_decorate = False # No animation
			layout.prop(settings, 'uv_planar_axis', expand=True)
			
			col = layout.column()
			col.prop(settings, 'uv_planar_centre')
			col = layout.column()
			col.prop(settings, 'uv_planar_size')
			
			layout.prop(settings, 'uv_planar_space', expand=True)
			
			layout.row().operator(MESHKIT_OT_uv_planar_project.bl_idname, icon="GROUP_UVS")
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit Planar UV panel")

class MESHKIT_PT_uv_planar_advanced(bpy.types.Panel):
	bl_idname = "MESHKIT_PT_uv_planar_advanced"
	bl_label = "Advanced"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_parent_id = "MESHKIT_PT_uv_planar"
	bl_options = {'DEFAULT_CLOSED'}
	category_preference = "uv_planar_category"

	@classmethod
	def poll(cls, context):
		return True
	
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			layout = self.layout
			layout.use_property_split = True
			layout.use_property_decorate = False # No animation
			
			layout.row().operator(MESHKIT_OT_uv_planar_load_selection.bl_idname, icon="SHADING_BBOX")
			
			layout.prop(settings, 'uv_planar_rotation', expand=True)
			layout.prop(settings, 'uv_planar_flip', expand=True)
			layout.prop(settings, 'uv_planar_align', expand=True)
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit Planar UV Advanced panel")



###########################################################################
# Registration

classes = (
	MESHKIT_OT_uv_planar_project,
	MESHKIT_OT_uv_planar_load_selection,
)

# Registered from the tab category set in the extension preferences, parent panel first
panels = [
	MESHKIT_PT_uv_planar,
	MESHKIT_PT_uv_planar_advanced,
]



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
