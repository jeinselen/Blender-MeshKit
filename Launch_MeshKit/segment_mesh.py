import bpy
import bmesh
from bisect import bisect_left
from mathutils import Vector
from mathutils import Matrix

from . import utility_panel

###########################################################################
# Main class

class MESHKIT_OT_segment_mesh(bpy.types.Operator):
	bl_idname = "meshkit.segment_mesh"
	bl_label = "Segment Mesh"
	bl_description = "Divide large meshes into grid-based components for more efficient rendering in realtime game engines"
	bl_options = {'REGISTER', 'UNDO'}
	
	@classmethod
	def poll(cls, context):
		obj = context.active_object
		return obj is not None and obj.type == 'MESH' and len(obj.data.polygons) > 0
	
	def invoke(self, context, event):
		return context.window_manager.invoke_props_dialog(self)
	
	def draw(self, context):
		try:
			layout = self.layout
			layout.label(text="Blender will be unresponsive while processing, proceed?")
		except Exception as exc:
			print(str(exc) + ' | Error in Mesh Kit Segment Mesh: Begin segmentation confirmation')
	
	def execute(self, context):
		settings = context.scene.meshkit_settings
		sizeX = settings.segment_mesh_tile_size[0]
		sizeY = settings.segment_mesh_tile_size[1]
		countX = settings.segment_mesh_tile_count[0]
		countY = settings.segment_mesh_tile_count[1]
		startX = sizeX * float(countX) * -0.5
		startY = sizeY * float(countY) * -0.5
		segment = settings.segment_mesh_tile_segment
		origin = settings.segment_mesh_tile_origin
		bounds = settings.segment_mesh_tile_bounds == "OUT"
		mesh_object = context.active_object
		original_active = mesh_object
		original_selection = tuple(context.selected_objects)
		original_mode = mesh_object.mode
		original_cursor = context.scene.cursor.matrix.copy()
		original_pivot = context.tool_settings.transform_pivot_point
		original_select_mode = tuple(context.tool_settings.mesh_select_mode)
		created = []
		tile_attribute_name = None
		completed = False
		try:
			# Keep only the source selected so the separation result is unambiguous.
			for obj in original_selection:
				obj.select_set(False)
			mesh_object.select_set(True)
			context.view_layer.objects.active = mesh_object
			context.tool_settings.mesh_select_mode = (False, False, True)
			bpy.ops.object.mode_set(mode='EDIT')
			bpy.ops.mesh.select_all(action='DESELECT')
			bpy.ops.object.mode_set(mode='OBJECT')
			bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
			
			# Calculate island centers once before assigning faces to tiles.
			if segment != "POLY":
				group = store_island_attributes_node_group()
				mod_name = None
				try:
					mod = mesh_object.modifiers.new(name="meshkit_store_island_attributes_temp", type='NODES')
					mod_name = mod.name
					mod.node_group = group
					if bpy.ops.object.modifier_apply(modifier=mod_name) != {'FINISHED'}:
						raise RuntimeError("Could not calculate mesh island positions")
				finally:
					if mod_name:
						remaining_mod = mesh_object.modifiers.get(mod_name)
						if remaining_mod is not None:
							mesh_object.modifiers.remove(remaining_mod)
					if group.users == 0:
						bpy.data.node_groups.remove(group)
			
			mesh_data = mesh_object.data
			island_name = {"AVERAGE": "island_mean", "WEIGHTED": "island_weighted"}.get(segment)
			island_attr = mesh_data.attributes.get(island_name) if island_name else None
			if island_name and island_attr is None:
				raise RuntimeError(f"Missing calculated attribute: {island_name}")
			
			# A face is assigned once. Interior boundary faces go to the lower tile.
			x_edges = [startX + sizeX * i for i in range(1, countX)]
			y_edges = [startY + sizeY * i for i in range(1, countY)]
			tile_attr = mesh_data.attributes.new(name="meshkit_segment_tile_temp", type='INT', domain='FACE')
			tile_attribute_name = tile_attr.name
			tile_counts = [0] * (countX * countY)
			for polygon in mesh_data.polygons:
				if island_attr is not None:
					pos = island_attr.data[polygon.index].vector
				else:
					pos = sum((mesh_data.vertices[i].co for i in polygon.vertices), Vector()) / len(polygon.vertices)
				if not bounds and (pos.x < startX or pos.x > startX + countX * sizeX or pos.y < startY or pos.y > startY + countY * sizeY):
					tile_attr.data[polygon.index].value = -1
					continue
				x = bisect_left(x_edges, pos.x)
				y = bisect_left(y_edges, pos.y)
				tile = x * countY + y
				tile_attr.data[polygon.index].value = tile
				tile_counts[tile] += 1
			
			source_name = mesh_object.name
			for x in range(countX):
				for y in range(countY):
					tile = x * countY + y
					if tile_counts[tile] == 0:
						continue
					before = {obj.as_pointer() for obj in context.selected_objects}
					bpy.ops.object.mode_set(mode='EDIT')
					try:
						bm = bmesh.from_edit_mesh(mesh_object.data)
						layer = bm.faces.layers.int.get(tile_attribute_name)
						if layer is None:
							raise RuntimeError("Tile assignment was lost during separation")
						bpy.ops.mesh.select_all(action='DESELECT')
						for face in bm.faces:
							if face[layer] == tile:
								face.select_set(True)
						bmesh.update_edit_mesh(mesh_object.data)
						if bpy.ops.mesh.separate(type='SELECTED') != {'FINISHED'}:
							raise RuntimeError(f"Could not separate tile {x}, {y}")
					finally:
						bpy.ops.object.mode_set(mode='OBJECT')
					new_objects = [obj for obj in context.selected_objects if obj.as_pointer() not in before]
					if len(new_objects) != 1:
						raise RuntimeError(f"Expected one new object for tile {x}, {y}; found {len(new_objects)}")
					separated_object = new_objects[0]
					created.append(separated_object)
					tile_name = f"{source_name}-Tile-{x}-{y}"
					separated_object.name = tile_name
					separated_object.data.name = tile_name
					separated_object.select_set(False)
					
					with context.temp_override(
							active_object=separated_object,
							editable_objects=[separated_object],
							object=separated_object,
							selectable_objects=[separated_object],
							selected_editable_objects=[separated_object],
							selected_objects=[separated_object]):
						if origin == "TILE":
							loc_x = startX + (x + 0.5) * sizeX
							loc_y = startY + (y + 0.5) * sizeY
							context.scene.cursor.matrix = Matrix.Translation((loc_x, loc_y, 0.0))
							bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
						elif origin == "BOX":
							context.tool_settings.transform_pivot_point = "BOUNDING_BOX_CENTER"
							bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY')
						elif origin == "MEDIAN":
							context.tool_settings.transform_pivot_point = "MEDIAN_POINT"
							bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY')
						elif origin == "MASS":
							bpy.ops.object.origin_set(type='ORIGIN_CENTER_OF_MASS')
						elif origin == "VOLUME":
							bpy.ops.object.origin_set(type='ORIGIN_CENTER_OF_VOLUME')
			
			for obj in (mesh_object, *created):
				attr = obj.data.attributes.get(tile_attribute_name)
				if attr is not None:
					obj.data.attributes.remove(attr)
			tile_attribute_name = None
			for obj in created:
				obj.select_set(True)
			if len(mesh_object.data.vertices) == 0 and created:
				orphan_mesh = mesh_object.data
				bpy.data.objects.remove(mesh_object, do_unlink=True)
				if orphan_mesh.users == 0:
					bpy.data.meshes.remove(orphan_mesh)
				context.view_layer.objects.active = created[0]
			completed = True
			return {'FINISHED'}
		finally:
			if tile_attribute_name is not None:
				for obj in (mesh_object, *created):
					attr = obj.data.attributes.get(tile_attribute_name)
					if attr is not None:
						obj.data.attributes.remove(attr)
			context.scene.cursor.matrix = original_cursor
			context.tool_settings.transform_pivot_point = original_pivot
			context.tool_settings.mesh_select_mode = original_select_mode
			if not completed:
				for obj in context.selected_objects:
					obj.select_set(False)
				for obj in original_selection:
					obj.select_set(True)
				context.view_layer.objects.active = original_active
				if original_mode != 'OBJECT':
					bpy.ops.object.mode_set(mode=original_mode)



# Many thanks to Brendan Parmer for making this easy https://github.com/BrendanParmer/NodeToPython
def store_island_attributes_node_group():
	store_island_attributes= bpy.data.node_groups.new(type = 'GeometryNodeTree', name = "meshkit_store_island_attributes_temp")
	
	#initialize store_island_attributes nodes
	#store_island_attributes outputs
	#output Geometry
	# Geometry sockets use the node-group interface.
	geo_out = store_island_attributes.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
	geo_out.attribute_domain = 'POINT'
	
	#node Group Output
	group_output = store_island_attributes.nodes.new("NodeGroupOutput")
	
	#store_island_attributes inputs
	#input Geometry
	geo_in = store_island_attributes.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
	geo_in.attribute_domain = 'POINT'
	
	#node Group Input
	group_input = store_island_attributes.nodes.new("NodeGroupInput")
	
	#node Mesh Island
	mesh_island = store_island_attributes.nodes.new("GeometryNodeInputMeshIsland")
	
	#node Position
	position = store_island_attributes.nodes.new("GeometryNodeInputPosition")
	
	#node Face Area
	face_area = store_island_attributes.nodes.new("GeometryNodeInputMeshFaceArea")
	
	#node Accumulate Field
	accumulate_field = store_island_attributes.nodes.new("GeometryNodeAccumulateField")
	accumulate_field.data_type = 'FLOAT_VECTOR'
	accumulate_field.domain = 'POINT'
	# Value is driven by the Position link below; Group ID by Island Index.
	
	#node Accumulate Field.001
	accumulate_field_001 = store_island_attributes.nodes.new("GeometryNodeAccumulateField")
	accumulate_field_001.data_type = 'INT'
	accumulate_field_001.domain = 'POINT'
	# Per-island point count: accumulate a constant 1, grouped by Island Index.
	accumulate_field_001.inputs["Value"].default_value = 1
	
	#node Accumulate Field.002
	accumulate_field_002 = store_island_attributes.nodes.new("GeometryNodeAccumulateField")
	accumulate_field_002.data_type = 'FLOAT_VECTOR'
	accumulate_field_002.domain = 'FACE'
	# Value is driven by the area-weighted position link below.
	
	#node Accumulate Field.003
	accumulate_field_003 = store_island_attributes.nodes.new("GeometryNodeAccumulateField")
	accumulate_field_003.data_type = 'FLOAT'
	accumulate_field_003.domain = 'FACE'
	# Value is driven by the Face Area link below.
	
	#node Vector Math
	vector_math = store_island_attributes.nodes.new("ShaderNodeVectorMath")
	vector_math.operation = 'DIVIDE'
	#Vector_002
	vector_math.inputs[2].default_value = (0.0, 0.0, 0.0)
	#Scale
	vector_math.inputs[3].default_value = 1.0
	
	#node Vector Math.001
	vector_math_001 = store_island_attributes.nodes.new("ShaderNodeVectorMath")
	vector_math_001.operation = 'SCALE'
	#Vector_001
	vector_math_001.inputs[1].default_value = (0.0, 0.0, 0.0)
	#Vector_002
	vector_math_001.inputs[2].default_value = (0.0, 0.0, 0.0)
	
	#node Vector Math.002
	vector_math_002 = store_island_attributes.nodes.new("ShaderNodeVectorMath")
	vector_math_002.operation = 'DIVIDE'
	#Vector_002
	vector_math_002.inputs[2].default_value = (0.0, 0.0, 0.0)
	#Scale
	vector_math_002.inputs[3].default_value = 1.0
	
	#node Store Named Attribute
	store_named_attribute = store_island_attributes.nodes.new("GeometryNodeStoreNamedAttribute")
	store_named_attribute.data_type = 'INT'
	store_named_attribute.domain = 'FACE'
	#Selection
	store_named_attribute.inputs["Selection"].default_value = True
	#Name
	store_named_attribute.inputs["Name"].default_value = "island_index"
	# Value (Int) is driven by the Island Index link below.
	
	#node Store Named Attribute.002
	store_named_attribute_002 = store_island_attributes.nodes.new("GeometryNodeStoreNamedAttribute")
	store_named_attribute_002.data_type = 'FLOAT_VECTOR'
	store_named_attribute_002.domain = 'FACE'
	#Selection
	store_named_attribute_002.inputs["Selection"].default_value = True
	#Name
	store_named_attribute_002.inputs["Name"].default_value = "island_mean"
	# Value (Vector) is driven by the Vector Math link below.
	
	#node Store Named Attribute.003
	store_named_attribute_003 = store_island_attributes.nodes.new("GeometryNodeStoreNamedAttribute")
	store_named_attribute_003.data_type = 'FLOAT_VECTOR'
	store_named_attribute_003.domain = 'FACE'
	#Selection
	store_named_attribute_003.inputs["Selection"].default_value = True
	#Name
	store_named_attribute_003.inputs["Name"].default_value = "island_weighted"
	# Value (Vector) is driven by the Vector Math link below.
	
	#Set locations
	group_output.location = (0.0, 0.0)
	group_input.location = (-720.0, 0.0)
	mesh_island.location = (-720.0, -100.0)
	position.location = (-900.0, -220.0)
	face_area.location = (-1080.0, -720.0)
	accumulate_field.location = (-720.0, -220.0)
	accumulate_field_001.location = (-720.0, -440.0)
	accumulate_field_002.location = (-720.0, -660.0)
	accumulate_field_003.location = (-720.0, -880.0)
	vector_math.location = (-540.0, -220.0)
	vector_math_001.location = (-900.0, -660.0)
	vector_math_002.location = (-540.0, -660.0)
	store_named_attribute.location = (-540.0, 0.0)
	store_named_attribute_002.location = (-360.0, 0.0)
	store_named_attribute_003.location = (-180.0, 0.0)
	
	#Set dimensions
	group_output.width, group_output.height = 140.0, 100.0
	group_input.width, group_input.height = 140.0, 100.0
	mesh_island.width, mesh_island.height = 140.0, 100.0
	position.width, position.height = 140.0, 100.0
	face_area.width, face_area.height = 140.0, 100.0
	accumulate_field.width, accumulate_field.height = 140.0, 100.0
	accumulate_field_001.width, accumulate_field_001.height = 140.0, 100.0
	accumulate_field_002.width, accumulate_field_002.height = 140.0, 100.0
	accumulate_field_003.width, accumulate_field_003.height = 140.0, 100.0
	vector_math.width, vector_math.height = 140.0, 100.0
	vector_math_001.width, vector_math_001.height = 140.0, 100.0
	vector_math_002.width, vector_math_002.height = 140.0, 100.0
	store_named_attribute.width, store_named_attribute.height = 140.0, 100.0
	store_named_attribute_002.width, store_named_attribute_002.height = 140.0, 100.0
	store_named_attribute_003.width, store_named_attribute_003.height = 140.0, 100.0
	
	#initialize store_island_attributes links
	#store_named_attribute_003.Geometry -> group_output.Geometry
	store_island_attributes.links.new(store_named_attribute_003.outputs[0], group_output.inputs[0])
	#face_area.Area -> accumulate_field_003.Value
	store_island_attributes.links.new(face_area.outputs[0], accumulate_field_003.inputs["Value"])
	#vector_math_001.Vector -> accumulate_field_002.Value
	store_island_attributes.links.new(vector_math_001.outputs[0], accumulate_field_002.inputs["Value"])
	#accumulate_field_002.Total -> vector_math_002.Vector
	store_island_attributes.links.new(accumulate_field_002.outputs["Total"], vector_math_002.inputs[0])
	#accumulate_field_003.Total -> vector_math_002.Vector
	store_island_attributes.links.new(accumulate_field_003.outputs["Total"], vector_math_002.inputs[1])
	#accumulate_field.Total -> vector_math.Vector
	store_island_attributes.links.new(accumulate_field.outputs["Total"], vector_math.inputs[0])
	#accumulate_field_001.Total -> vector_math.Vector
	store_island_attributes.links.new(accumulate_field_001.outputs["Total"], vector_math.inputs[1])
	#face_area.Area -> vector_math_001.Scale
	store_island_attributes.links.new(face_area.outputs[0], vector_math_001.inputs[3])
	#position.Position -> accumulate_field.Value
	store_island_attributes.links.new(position.outputs[0], accumulate_field.inputs["Value"])
	#group_input.Geometry -> store_named_attribute.Geometry
	store_island_attributes.links.new(group_input.outputs[0], store_named_attribute.inputs[0])
	#store_named_attribute.Geometry -> store_named_attribute_002.Geometry
	store_island_attributes.links.new(store_named_attribute.outputs[0], store_named_attribute_002.inputs[0])
	#store_named_attribute_002.Geometry -> store_named_attribute_003.Geometry
	store_island_attributes.links.new(store_named_attribute_002.outputs[0], store_named_attribute_003.inputs[0])
	#mesh_island.Island Index -> store_named_attribute.Value
	store_island_attributes.links.new(mesh_island.outputs["Island Index"], store_named_attribute.inputs["Value"])
	#vector_math.Vector -> store_named_attribute_002.Value
	store_island_attributes.links.new(vector_math.outputs[0], store_named_attribute_002.inputs["Value"])
	#vector_math_002.Vector -> store_named_attribute_003.Value
	store_island_attributes.links.new(vector_math_002.outputs[0], store_named_attribute_003.inputs["Value"])
	#mesh_island.Island Index -> accumulate_field.Group ID
	store_island_attributes.links.new(mesh_island.outputs["Island Index"], accumulate_field.inputs["Group ID"])
	#mesh_island.Island Index -> accumulate_field_001.Group ID
	store_island_attributes.links.new(mesh_island.outputs["Island Index"], accumulate_field_001.inputs["Group ID"])
	#mesh_island.Island Index -> accumulate_field_002.Group ID
	store_island_attributes.links.new(mesh_island.outputs["Island Index"], accumulate_field_002.inputs["Group ID"])
	#mesh_island.Island Index -> accumulate_field_003.Group ID
	store_island_attributes.links.new(mesh_island.outputs["Island Index"], accumulate_field_003.inputs["Group ID"])
	#position.Position -> vector_math_001.Vector
	store_island_attributes.links.new(position.outputs[0], vector_math_001.inputs[0])
	return store_island_attributes



def meshkit_segment_mesh_preview(self, context):
	mesh_name = "meshkit_segment_mesh_preview_temp"
	
	# Remove existing mesh data block (and associated object) if it exists
	if mesh_name in bpy.data.meshes:
		bpy.data.meshes.remove(bpy.data.meshes[mesh_name])
	
	settings = context.scene.meshkit_settings
	
	# Stop now if the preview mesh is disabled
	if not settings.segment_mesh_show_preview:
		# Done
		return None
	
	# Set up local variables
	sizeX = settings.segment_mesh_tile_size[0]
	sizeY = settings.segment_mesh_tile_size[1]
	countX = settings.segment_mesh_tile_count[0]
	countY = settings.segment_mesh_tile_count[1]
	
	# Save the current object selection
	active_object_name = str(context.active_object.name) if context.active_object else False
	selected_objects = [obj for obj in context.selected_objects]
	
	# Create primitive grid
	bpy.ops.mesh.primitive_grid_add(
		x_subdivisions=countX,
		y_subdivisions=countY,
		size=1,
		enter_editmode=False,
		align='WORLD',
		location=(0.0, 0.0, 0.0),
		rotation=(0.0, 0.0, 0.0),
		scale=(sizeX * countX, sizeY * countY, 1.0))
	
	# Set scale
	context.active_object.scale = (sizeX * countX, sizeY * countY, 1.0)
	bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
	
	# Convert to wireframe and disable for rendering
	bpy.ops.object.modifier_add(type='WIREFRAME')
	context.object.modifiers["Wireframe"].thickness = float(max(sizeX, sizeY)) * 0.05
#	bpy.ops.object.modifier_apply()
	context.object.hide_render = True
	
	# Rename object and mesh data block
	context.active_object.name = mesh_name
	context.active_object.data.name = mesh_name
	
	# Reset selection
	context.active_object.select_set(False)
	if active_object_name:
		context.view_layer.objects.active = bpy.data.objects[active_object_name]
	# If one or more objects were originally selected, restore that selection set
	if len(selected_objects) >= 1:
		# Re-select previously selected objects
		for obj in selected_objects:
			obj.select_set(True)
	
	# Done
	return None



###########################################################################
# UI rendering class

class MESHKIT_PT_segment_mesh(bpy.types.Panel):
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_category = "Launch"
	bl_order = 38
	bl_options = {'DEFAULT_CLOSED'}
	bl_label = "Segment Mesh"
	bl_idname = "MESHKIT_PT_segment_mesh"
	category_preference = "segment_mesh_category"
	
	@classmethod
	def poll(cls, context):
		return True
	
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			# Check if mesh object is selected
			if context.active_object and context.active_object.type == 'MESH' and len(context.active_object.data.polygons) > 0:
				button_title = "Create " + str(settings.segment_mesh_tile_count[0] * settings.segment_mesh_tile_count[1]) + " Segments"
				button_icon = "MESH_GRID"
			else:
				button_title = "Select Mesh"
				button_icon = "OUTLINER_DATA_MESH"
			
			# UI Layout
			layout = self.layout
			layout.use_property_decorate = False # No animation
			layout.use_property_split = True
			
			layout.prop(settings, 'segment_mesh_tile_size')
			layout.prop(settings, 'segment_mesh_tile_count')
			col = layout.column(align=True)
			col.prop(settings, 'segment_mesh_tile_bounds')
			col.prop(settings, 'segment_mesh_tile_segment')
			col.prop(settings, 'segment_mesh_tile_origin')
			layout.prop(settings, 'segment_mesh_show_preview')
			
			layout.operator(MESHKIT_OT_segment_mesh.bl_idname, text = button_title, icon = button_icon)
		
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit Segment Mesh panel")



###########################################################################
# Registration

classes = (
	MESHKIT_OT_segment_mesh,
)

# Registered from the tab category set in the extension preferences
panels = [MESHKIT_PT_segment_mesh]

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
