import bpy
import numpy as np

from . import utility_panel
from .utility_mode import restore_mode
from .utility_shape_keys import read_coordinates, write_coordinates

###########################################################################
# Helper functions

def get_uv_selection(context, mesh):
	# Returns one boolean per mesh loop describing whether that UV point is selected in the UV editor
	# The mesh must be in Object Mode so Edit Mode selection changes have been written back to the mesh
	loop_count = len(mesh.loops)
	selected = np.zeros(loop_count, dtype=np.bool_)
	if loop_count == 0:
		return selected
	
	# Faces hidden in the 3D viewport are never available in the UV editor
	poly_hide = np.zeros(len(mesh.polygons), dtype=np.bool_)
	mesh.polygons.foreach_get("hide", poly_hide)
	loop_totals = np.zeros(len(mesh.polygons), dtype=np.int32)
	mesh.polygons.foreach_get("loop_total", loop_totals)
	loop_visible = np.repeat(~poly_hide, loop_totals)
	
	if context.tool_settings.use_uv_select_sync:
		# With sync selection the UV editor mirrors the mesh selection
		vert_select = np.zeros(len(mesh.vertices), dtype=np.bool_)
		mesh.vertices.foreach_get("select", vert_select)
		loop_verts = np.zeros(loop_count, dtype=np.int32)
		mesh.loops.foreach_get("vertex_index", loop_verts)
		selected = vert_select[loop_verts]
	else:
		# Without sync selection only selected faces are shown, and each has its own UV point selection
		# A missing attribute means that nothing is selected
		attribute = mesh.attributes.get(".uv_select_vert")
		if attribute is None or attribute.domain != 'CORNER' or len(attribute.data) != loop_count:
			return selected
		attribute.data.foreach_get("value", selected)
		poly_select = np.zeros(len(mesh.polygons), dtype=np.bool_)
		mesh.polygons.foreach_get("select", poly_select)
		selected = selected & np.repeat(poly_select, loop_totals)
	
	return selected & loop_visible

###########################################################################
# Main class

class MESHKIT_OT_vertex_quantize(bpy.types.Operator):
	bl_idname = "meshkit.vertex_quantize"
	bl_label = "Vertex Quantize"
	bl_description = "Snap vertices to custom quantization steps"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH' and bool(obj.data.vertices)

	@restore_mode
	def execute(self, context):
		if not context.active_object or not context.active_object.data.vertices:
			print("Error in Mesh Kit Vertex Quantize operation (vertex data not available)")
			return {'CANCELLED'}
		
		settings = context.scene.meshkit_settings
		# Set up local variables
		if settings.vertex_quantize_dimensions == 'UNIFORM':
			quantX = quantY = quantZ = settings.vertex_quantize_uniform
		else:
			quantX = settings.vertex_quantize_xyz[0] # X quantization
			quantY = settings.vertex_quantize_xyz[1] # Y quantization
			quantZ = settings.vertex_quantize_xyz[2] # Z quantization
		
		# Get current mode and save it
		mode = context.active_object.mode
		
		# Switch to object mode
		bpy.ops.object.mode_set(mode='OBJECT')
		
		# Get selected vertices
		obj = context.active_object
		selected = np.zeros(len(obj.data.vertices), dtype=np.bool_)
		obj.data.vertices.foreach_get("select", selected)
		
		# Process vertices (written to the active shape key when the mesh has shape keys, otherwise edits are reverted from the Basis key)
		coords = read_coordinates(obj)
		for axis, quant in enumerate((quantX, quantY, quantZ)):
			if quant > 0.0:
				coords[selected, axis] = np.round(coords[selected, axis] / quant) * quant
		write_coordinates(obj, coords)
		
		# Reset mode to original
		bpy.ops.object.mode_set(mode=mode)
		
		# Done
		return {'FINISHED'}

class MESHKIT_OT_uv_quantize(bpy.types.Operator):
	bl_idname = "meshkit.uv_quantize"
	bl_label = "UV Quantize"
	bl_description = "Snap UV points to custom quantization steps"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH' and obj.data.uv_layers.active is not None

	@restore_mode
	def execute(self, context):
		if not context.active_object or not context.active_object.data or not context.active_object.data.uv_layers.active:
			print("Error in Mesh Kit UV Quantize operation (UV data not available)")
			return {'CANCELLED'}
		
		settings = context.scene.meshkit_settings
		# Set up local variables
		if settings.uv_quantize_type == 'DIV':
			if settings.uv_quantize_dimensions == 'UNIFORM':
				quantX = quantY = float(settings.uv_quantize_div_uniform)
			else:
				quantX = float(settings.uv_quantize_div[0]) # X quantization
				quantY = float(settings.uv_quantize_div[1]) # Y quantization
		else:
			if settings.uv_quantize_dimensions == 'UNIFORM':
				quantX = quantY = float(settings.uv_quantize_val_uniform)
			else:
				quantX = settings.uv_quantize_val[0] # X quantization
				quantY = settings.uv_quantize_val[1] # Y quantization
		
		# Get current mode and save it
		mode = context.active_object.mode
		
		# Switch to object mode
		bpy.ops.object.mode_set(mode='OBJECT')
		
		# Get object and active UV layer
		obj = context.active_object.data
		uv_layer = obj.uv_layers.active.data
		
		# Read the UV selection state (MeshUVLoop.select no longer exists)
		uv_select = get_uv_selection(context, obj)
		
		# Iterate over every polygon
		for poly in obj.polygons:
			
			# Iterate over every loop
			for loop_index in poly.loop_indices:
				
				# If selected
				if uv_select[loop_index]:
					uv = uv_layer[loop_index].uv
					# If the quantization is defined in divisions
					if settings.uv_quantize_type == 'DIV':
						# Only process if a value greater than zero is provided
						if quantX > 0.0:
							uv.x = round(uv.x * quantX) / quantX
						if quantY > 0.0:
							uv.y = round(uv.y * quantY) / quantY
					# If the quantization is defined in units
					else:
						# Only process if a value greater than zero is provided
						if quantX > 0.0:
							uv.x = round(uv.x / quantX) * quantX
						if quantY > 0.0:
							uv.y = round(uv.y / quantY) * quantY
		
		# Reset mode to original
		bpy.ops.object.mode_set(mode=mode)
		
		# Done
		return {'FINISHED'}

###########################################################################
# UI rendering classes

class MESHKIT_PT_vertex_quantize(bpy.types.Panel):
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_category = "Launch"
	bl_order = 32
	bl_options = {'DEFAULT_CLOSED'}
	bl_label = "Vertex Quantize"
	bl_idname = "MESHKIT_PT_vertex_quantize"
	category_preference = "vertex_quantize_category"

	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH'
	
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			layout = self.layout
			layout.use_property_decorate = False # No animation
			
			# Display settings
			col = layout.column(align=True)
			row = col.row(align=True)
			row.prop(settings, 'vertex_quantize_dimensions', expand=True)
			if settings.vertex_quantize_dimensions == 'UNIFORM':
				col.prop(settings, 'vertex_quantize_uniform', text='')
			else:
				row = col.row(align=True)
				row.prop(settings, 'vertex_quantize_xyz', text='')
			
			# Display button
			layout.operator(MESHKIT_OT_vertex_quantize.bl_idname)
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit Vertex Quantize panel")

class MESHKIT_PT_uv_quantize(bpy.types.Panel):
	bl_space_type = "IMAGE_EDITOR"
	bl_region_type = "UI"
	bl_category = 'Image'
	bl_order = 32
	bl_options = {'DEFAULT_CLOSED'}
	bl_label = "UV Quantize"
	bl_idname = "MESHKIT_PT_uv_quantize"
	category_preference = "uv_quantize_category"

	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return context.area.ui_type == 'UV' and obj is not None and obj.type == 'MESH' and bool(obj.data.uv_layers)
			
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			layout = self.layout
			layout.use_property_decorate = False # No animation
			
			# Display settings
			col = layout.column(align=True)
			row = col.row(align=True)
			row.prop(settings, 'uv_quantize_type', expand=True)
			row = col.row(align=True)
			row.prop(settings, 'uv_quantize_dimensions', expand=True)
			if settings.uv_quantize_type == 'DIV':
				row = col.row(align=True)
				if settings.uv_quantize_dimensions == 'UNIFORM':
					row.prop(settings, 'uv_quantize_div_uniform', text='')
				else:
					row.prop(settings, 'uv_quantize_div', text='')
			else:
				row = col.row(align=True)
				if settings.uv_quantize_dimensions == 'UNIFORM':
					row.prop(settings, 'uv_quantize_val_uniform', text='')
				else:
					row.prop(settings, 'uv_quantize_val', text='')
			
			# Display button
			layout.operator(MESHKIT_OT_uv_quantize.bl_idname)
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit UV Quantize panel")



###########################################################################
# Registration

classes = [
	MESHKIT_OT_vertex_quantize,
	MESHKIT_OT_uv_quantize,
]

# Registered from the tab categories set in the extension preferences
panels = [
	MESHKIT_PT_vertex_quantize,
	MESHKIT_PT_uv_quantize,
]

keymaps = []



def register():
	for cls in classes:
		bpy.utils.register_class(cls)

	utility_panel.register_panels(panels)

	wm = bpy.context.window_manager
	kc = wm.keyconfigs.addon
	if kc:
		# Quantize in 3D View
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_vertex_quantize.bl_idname, type='Q', value='PRESS', shift=True)
		keymaps.append((km, kmi))

		# Quantize in UV Editor
		km = wm.keyconfigs.addon.keymaps.new(name='UV Editor', space_type='IMAGE_EDITOR')
		kmi = km.keymap_items.new(MESHKIT_OT_uv_quantize.bl_idname, type='Q', value='PRESS', shift=True)
		keymaps.append((km, kmi))



def unregister():
	for km, kmi in keymaps:
		km.keymap_items.remove(kmi)
	keymaps.clear()

	utility_panel.unregister_panels(panels)

	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
