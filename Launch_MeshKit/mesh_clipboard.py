import bpy
from mathutils import Matrix

from . import utility_panel

###########################################################################
# Helper functions

def has_selected_geometry(obj):
	# Checks for selected geometry on an object in Edit Mode
	if obj.type == 'MESH':
		return obj.data.total_vert_sel > 0
	for spline in obj.data.splines:
		if any(point.select for point in spline.points):
			return True
		if any(point.select_control_point or point.select_left_handle or point.select_right_handle for point in spline.bezier_points):
			return True
	return False

###########################################################################
# Main classes

class MESHKIT_OT_mesh_clipboard_copy(bpy.types.Operator):
	bl_idname = 'meshkit.mesh_clipboard_copy'
	bl_label = 'Cut/Copy Geometry'
	bl_description = "Cuts or copies selected geometry from the active object"
	bl_options = {'REGISTER', 'UNDO'}
	
	copy: bpy.props.BoolProperty()
	
	@classmethod
	def poll(cls, context):
		return (
			context.active_object
			and context.active_object.type in {'MESH', 'CURVE', 'SURFACE'}
			and context.mode in {'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'}
		)
	
	def execute(self, context):
		# Get the current active object
		active_object = context.active_object
		
		# Stop before changing anything if there is no geometry selected
		if not has_selected_geometry(active_object):
			self.report({'ERROR'}, 'Nothing selected to ' + ('copy' if self.copy else 'cut'))
			return {'CANCELLED'}
		
		# Switch to object mode to ensure modified object selections are recognised in edit mode
		# Toggling between object/edit is also required for Blender to recognise geometry selection changes (why is this a thing)
		bpy.ops.object.mode_set(mode='OBJECT')
		
		# Save the current object selection
		# To prevent weirdness, only cut/copy geometry from the active object
		selected_objects = [obj for obj in context.selected_objects]
				
		# Select only the active object
		for obj in context.selected_objects:
			if obj != active_object:
				obj.select_set(False)
		
		# Toggle back into edit mode (even without object selection changes, this is required for Blender geometry selection recognition)
		bpy.ops.object.mode_set(mode='EDIT')
		
		# Split the selected geometry into a new object
		# If copy is enabled, preserve selection state and duplicate the selection first
		original_selection = []
		
		# Track existing objects so the separated object can be identified afterwards
		objects_before = {obj.as_pointer() for obj in bpy.data.objects}
		
		if active_object.type == 'MESH':
			if self.copy:
				# Vertex selection mode
				if context.tool_settings.mesh_select_mode[0]:
					for i, v in enumerate(active_object.data.vertices):
						original_selection.append( active_object.data.vertices[i].select)
				# Edge selection mode
				elif context.tool_settings.mesh_select_mode[1]:
					original_selection = [e.select for e in active_object.data.edges]
				# Face selection mode
				elif context.tool_settings.mesh_select_mode[2]:
					original_selection = [p.select for p in active_object.data.polygons]
				# Duplicate selection
				bpy.ops.mesh.duplicate()
			# Separate selection
			try:
				bpy.ops.mesh.separate(type='SELECTED')
			except RuntimeError as exc:
				self.report({'ERROR'}, 'Could not separate geometry: ' + str(exc).strip())
				return {'CANCELLED'}
		else:
			if self.copy:
				# Get each curve or surface spline (Bezier splines use bezier_points, all other types use points)
				for spline in active_object.data.splines:
					original_selection.append((
						[p.select for p in spline.points],
						[(p.select_control_point, p.select_left_handle, p.select_right_handle) for p in spline.bezier_points]
					))
				# Duplicate selection
				bpy.ops.curve.duplicate() # bpy.ops.curve.duplicate_move()
			# Separate selection
			try:
				bpy.ops.curve.separate()
			except RuntimeError as exc:
				self.report({'ERROR'}, 'Could not separate geometry: ' + str(exc).strip())
				return {'CANCELLED'}
		
		# The separated object is the only object that didn't exist before; anything else means the clipboard can't be trusted, so the active object is never touched
		new_objects = [obj for obj in bpy.data.objects if obj.as_pointer() not in objects_before]
		if len(new_objects) != 1:
			self.report({'ERROR'}, 'Expected one separated object but found ' + str(len(new_objects)) + ', clipboard unchanged')
			return {'CANCELLED'}
		temp_object = new_objects[0]
		
		# Restore the original selection
		if len(original_selection) > 0:
			if active_object.type == 'MESH':
				# Switch into object mode to set vertex selection state without converting to bmesh
				bpy.ops.object.mode_set(mode='OBJECT')
				
				# Vertex selection mode
				if context.tool_settings.mesh_select_mode[0]:
					for i, v in enumerate(active_object.data.vertices):
						v.select = original_selection[i]
				# Edge selection mode
				elif context.tool_settings.mesh_select_mode[1]:
					for i, e in enumerate(active_object.data.edges):
						e.select = original_selection[i]
				# Face selection mode
				elif context.tool_settings.mesh_select_mode[2]:
					for i, p in enumerate(active_object.data.polygons):
						p.select = original_selection[i]
				
				# Switch back to edit mode
				bpy.ops.object.mode_set(mode='EDIT')
			else:
				for spline, (point_states, bezier_states) in zip(active_object.data.splines, original_selection):
					for p, state in zip(spline.points, point_states):
						p.select = state
					for p, (control, left, right) in zip(spline.bezier_points, bezier_states):
						p.select_control_point = control
						p.select_left_handle = left
						p.select_right_handle = right
		
		# Rename the separated object and get its data block reference
		temp_object.name = 'meshkit_clipboard_temp'
		data_block = temp_object.data
		
		# Target clipboard name
		clipboard_name = 'meshkit_clipboard_' + active_object.type.lower()
		
		# Remove previous persistent clipboard data if it exists
		if temp_object.type == 'MESH' and bpy.data.meshes.get(clipboard_name):
			bpy.data.meshes.remove(bpy.data.meshes.get(clipboard_name))
		elif temp_object.type == 'CURVE' and bpy.data.curves.get(clipboard_name):
			bpy.data.curves.remove(bpy.data.curves.get(clipboard_name))
		elif temp_object.type == 'SURFACE' and bpy.data.curves.get(clipboard_name):
			bpy.data.curves.remove(bpy.data.curves.get(clipboard_name))
		
		# Rename the data block and save it as persistent
		data_block = temp_object.data
		data_block.name = clipboard_name
		data_block.use_fake_user = True
				
		# Delete the temporary object
		bpy.data.objects.remove(temp_object)
		
		# If more than one object was originally selected, restore that selection set
		if len(selected_objects) > 1:
			# If we don't change modes when re-selecting the original objects, the selection will be updated but the multiple objects selected will remain in object mode
			bpy.ops.object.mode_set(mode='OBJECT')
			# Re-select previously selected objects
			for obj in selected_objects:
				obj.select_set(True)
			# Switch back to edit mode, ensuring all selected objects are editable
			bpy.ops.object.mode_set(mode='EDIT')
		
#		print('element(s) copied')
		return {'FINISHED'}

class MESHKIT_OT_mesh_clipboard_paste(bpy.types.Operator):
	bl_idname = 'meshkit.mesh_clipboard_paste'
	bl_label = 'Paste Geometry'
	bl_description = "Pastes geometry to the active object"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		return (
			context.active_object
			and context.active_object.type in {'MESH', 'CURVE', 'SURFACE'}
			and context.mode in {'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'}
			and (
				bpy.data.meshes.get('meshkit_clipboard_' + context.active_object.type.lower())
				or bpy.data.curves.get('meshkit_clipboard_' + context.active_object.type.lower())
			)
		)
	
	def execute(self, context):
		# Switch to object mode to ensure modified object selections are recognised in edit mode
		# Toggling between object/edit is also required for Blender to recognise geometry selection changes (why is this a thing)
		bpy.ops.object.mode_set(mode='OBJECT')
		
		# Save the current object selection
		# To prevent weirdness, only cut/copy geometry from the active object
		selected_objects = [obj for obj in context.selected_objects]
		
		# Get the current active object
		active_object = context.active_object
		
		# Select only the active object
		for obj in context.selected_objects:
			if obj != active_object:
				obj.select_set(False)
				
		# Toggle back into edit mode (even without object selection changes, this is required for Blender geometry selection recognition)
		bpy.ops.object.mode_set(mode='EDIT')
		
		# Select everything, to be inverted after joining
		if active_object.type == 'MESH':
			bpy.ops.mesh.select_all(action='SELECT')
		else:
			bpy.ops.curve.select_all(action='SELECT')
			# This appears to not be working on nurb surfaces, and I don't know why
		
		# Switch to object mode for joining
		bpy.ops.object.mode_set(mode='OBJECT')
		
		# Source clipboard name (we've already checked that it exists)
		clipboard_name = 'meshkit_clipboard_' + active_object.type.lower()
		
		# Create a new object
		if active_object.type == 'MESH':
			pasted_object = bpy.data.objects.new(clipboard_name, bpy.data.meshes[clipboard_name])
		else:
			pasted_object = bpy.data.objects.new(clipboard_name, bpy.data.curves[clipboard_name])
		
		# Link the new object to the scene
		context.scene.collection.objects.link(pasted_object)
		
		# Clipboard geometry is pasted in the active object's local space, so the temporary object's world matrix must match exactly
		# Parenting with identity transforms covers parents, delta transforms, any rotation mode, and shear that loc/rot/scale can't represent
		pasted_object.parent = active_object
		pasted_object.matrix_parent_inverse = Matrix.Identity(4)
		pasted_object.matrix_basis = Matrix.Identity(4)
		
		# Select the new object
		pasted_object.select_set(True)
		
		# Update the viewport and scene
		context.view_layer.update()
		
		# Join pasted object with active object
		bpy.ops.object.join()
		
		# Switch to edit mode
		bpy.ops.object.mode_set(mode='EDIT')
		
		# Invert selection so that the joined geometry is selected
		if active_object.type == 'MESH':
			bpy.ops.mesh.select_all(action='INVERT')
		else:
			bpy.ops.curve.select_all(action='INVERT')
			# This appears to not be working on nurb surfaces, and I don't know why
		
		# If more than one object was originally selected, restore that selection set
		if len(selected_objects) > 1:
			# If we don't change modes when re-selecting the original objects, the selection will be updated but the multiple objects selected will remain in object mode
			bpy.ops.object.mode_set(mode='OBJECT')
			# Re-select previously selected objects
			for obj in selected_objects:
				obj.select_set(True)
			# Switch back to edit mode, ensuring all selected objects are editable
			bpy.ops.object.mode_set(mode='EDIT')
		
#		print('element(s) pasted')
		return {'FINISHED'}

###########################################################################
# Plugin preferences

	# Potential features:
	# Option to disable clipboard data preservation (would not persist between close/open cycles)
	# Option to preserve world space location (could be tricky since we're removing the object reference)

###########################################################################
# UI rendering class

class MESHKIT_PT_mesh_clipboard(bpy.types.Panel):
	"""Cut, copy, and paste geometry"""
	bl_idname = 'MESHKIT_PT_mesh_clipboard'
	bl_label = 'Copy Paste Geometry'
	bl_space_type = 'VIEW_3D'
	bl_region_type = 'UI'
	bl_category = "Launch"
	bl_order = 39
	bl_options = {'DEFAULT_CLOSED'}
	category_preference = "mesh_clipboard_category"

	@classmethod
	def poll(cls, context):
		return True
			
	def draw(self, context):
		try:
			layout = self.layout
			layout.use_property_decorate = False # No animation
			
			row = layout.row(align = True)
			button_cut = row.operator(MESHKIT_OT_mesh_clipboard_copy.bl_idname, text = 'Cut')
			button_cut.copy = False
			button_copy = row.operator(MESHKIT_OT_mesh_clipboard_copy.bl_idname, text = 'Copy')
			button_copy.copy = True
			button_paste = row.operator(MESHKIT_OT_mesh_clipboard_paste.bl_idname, text = 'Paste')
			
			# Check for existing temporary objects and display the results
			box = layout.box()
			clipboardList = []
			if bpy.data.meshes.get('meshkit_clipboard_mesh'):
				clipboardList.append('Mesh')
			if bpy.data.curves.get('meshkit_clipboard_curve'):
				clipboardList.append('Curve')
			if bpy.data.curves.get('meshkit_clipboard_surface'):
				clipboardList.append('Nurb')
			if bpy.data.metaballs.get('meshkit_clipboard_meta'):
				clipboardList.append('Meta')
			box.label(text = 'Copied: ' + ', '.join(clipboardList))
		except Exception as exc:
			print(str(exc) + ' | Error in Mesh Kit Copy Paste Geometry panel')



###########################################################################
# Registration

classes = (
	MESHKIT_OT_mesh_clipboard_copy,
	MESHKIT_OT_mesh_clipboard_paste,
)

# Registered from the tab category set in the extension preferences
panels = [MESHKIT_PT_mesh_clipboard]

keymaps = []



def register():
	for cls in classes:
		bpy.utils.register_class(cls)

	# Register panels
	utility_panel.register_panels(panels)

	wm = bpy.context.window_manager
	kc = wm.keyconfigs.addon
	if kc:
		# Cut Windows
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_mesh_clipboard_copy.bl_idname, 'X', 'PRESS', ctrl=True)
		kmi.properties.copy = False
		keymaps.append((km, kmi))

		# Cut MacOS
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_mesh_clipboard_copy.bl_idname, 'X', 'PRESS', oskey=True)
		kmi.properties.copy = False
		keymaps.append((km, kmi))

		# Copy Windows
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_mesh_clipboard_copy.bl_idname, 'C', 'PRESS', ctrl=True)
		kmi.properties.copy = True
		keymaps.append((km, kmi))

		# Copy MacOS
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_mesh_clipboard_copy.bl_idname, 'C', 'PRESS', oskey=True)
		kmi.properties.copy = True
		keymaps.append((km, kmi))

		# Paste Windows
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_mesh_clipboard_paste.bl_idname, 'V', 'PRESS', ctrl=True)
		keymaps.append((km, kmi))

		# Paste MacOS
		km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
		kmi = km.keymap_items.new(MESHKIT_OT_mesh_clipboard_paste.bl_idname, 'V', 'PRESS', oskey=True)
		keymaps.append((km, kmi))



def unregister():
	for km, kmi in keymaps:
		km.keymap_items.remove(kmi)
	keymaps.clear()

	# Unregister panels
	utility_panel.unregister_panels(panels)

	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
