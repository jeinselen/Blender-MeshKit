import bpy
import bmesh
import numpy as np
from mathutils import Matrix

from . import utility_panel

###########################################################################
# Main class

class MESHKIT_OT_mesh_segment(bpy.types.Operator):
	bl_idname = "meshkit.mesh_segment"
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
		sizeX = settings.mesh_segment_tile_size[0]
		sizeY = settings.mesh_segment_tile_size[1]
		countX = settings.mesh_segment_tile_count[0]
		countY = settings.mesh_segment_tile_count[1]
		startX = sizeX * float(countX) * -0.5
		startY = sizeY * float(countY) * -0.5
		segment = settings.mesh_segment_tile_segment
		origin = settings.mesh_segment_tile_origin
		bounds = settings.mesh_segment_tile_bounds == "OUT"
		mesh_object = context.active_object
		original_active = mesh_object
		original_selection = tuple(context.selected_objects)
		original_mode = mesh_object.mode
		original_mesh = mesh_object.data
		original_basis = mesh_object.matrix_basis.copy()
		original_cursor = context.scene.cursor.matrix.copy()
		original_pivot = context.tool_settings.transform_pivot_point
		transaction_mesh = None
		created = []
		created_meshes = []
		completed = False
		try:
			# Keep only the source selected so the separation result is unambiguous.
			for obj in original_selection:
				obj.select_set(False)
			mesh_object.select_set(True)
			context.view_layer.objects.active = mesh_object
			# Edit Mode changes must be written back to the mesh before it is read
			if original_mode != 'OBJECT':
				bpy.ops.object.mode_set(mode='OBJECT')
			# Keep the original datablock untouched until every tile has been created.
			# This also makes the mesh single-user before applying transforms.
			transaction_mesh = original_mesh.copy()
			mesh_object.data = transaction_mesh
			bpy.ops.object.transform_apply(location=True, rotation=True, scale=True, isolate_users=True)
			
			mesh_data = mesh_object.data
			polygon_count = len(mesh_data.polygons)
			
			# Calculate polygon positions once (island centers or polygon centers, no modifiers are applied so shape keys are left intact)
			if segment == "POLY":
				positions = np.zeros(polygon_count * 3, dtype=np.float64)
				mesh_data.polygons.foreach_get("center", positions)
				positions = positions.reshape(-1, 3)
			else:
				positions = calculate_island_positions(mesh_data, weighted=(segment == "WEIGHTED"))
			
			# A face is assigned once. Interior boundary faces go to the lower tile (-1 means the face is outside the tile area and stays on the source).
			x_edges = [startX + sizeX * i for i in range(1, countX)]
			y_edges = [startY + sizeY * i for i in range(1, countY)]
			tile_x = np.searchsorted(x_edges, positions[:, 0], side='left')
			tile_y = np.searchsorted(y_edges, positions[:, 1], side='left')
			if not bounds:
				outside = (positions[:, 0] < startX) | (positions[:, 0] > startX + countX * sizeX) | (positions[:, 1] < startY) | (positions[:, 1] > startY + countY * sizeY)
				tile_x = np.where(outside, -1, tile_x)
			
			# Faces and tiles are split in a single pass per column and per tile, without toggling Edit Mode or running operators on the whole mesh
			# Loose vertices and edges stay on the source, so tiles are built from a copy containing only faces
			assigned = tile_x >= 0
			work_x = tile_x[assigned]
			work_y = tile_y[assigned]
			work_mesh = make_work_mesh(mesh_data, assigned)
			created_meshes.append(work_mesh)
			
			source_name = mesh_object.name
			for x in range(countX):
				column_mask = work_x == x
				if not column_mask.any():
					continue
				column_mesh = subset_mesh(work_mesh, column_mask, f"{source_name}-Column-{x}")
				column_y = work_y[column_mask]
				try:
					for y in range(countY):
						tile_mask = column_y == y
						if not tile_mask.any():
							continue
						tile_name = f"{source_name}-Tile-{x}-{y}"
						tile_mesh = subset_mesh(column_mesh, tile_mask, tile_name)
						created_meshes.append(tile_mesh)
						if len(tile_mesh.polygons) != int(tile_mask.sum()):
							raise RuntimeError(f"Tile {x}, {y} has an unexpected polygon count")
						
						# Duplicate the source object (modifiers, collections, parent, and so on) with the tile mesh
						separated_object = mesh_object.copy()
						separated_object.data = tile_mesh
						separated_object.name = tile_name
						for collection in mesh_object.users_collection:
							collection.objects.link(separated_object)
						created.append(separated_object)
						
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
				finally:
					bpy.data.meshes.remove(column_mesh)
			
			# Remove the separated faces from the source, leaving only unassigned faces and loose geometry
			if created:
				remove_polygons(mesh_data, assigned)
			
			# The temporary working copies are no longer needed (the tile meshes are kept)
			for mesh in created_meshes:
				if mesh.users == 0:
					bpy.data.meshes.remove(mesh)
			created_meshes.clear()
			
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
		except Exception as exc:
			# Report failures to the user instead of raising to the console (cleanup still runs in the finally block)
			self.report({'ERROR'}, "Segment Mesh failed: " + (str(exc).strip() or exc.__class__.__name__))
			return {'CANCELLED'}
		finally:
			context.scene.cursor.matrix = original_cursor
			context.tool_settings.transform_pivot_point = original_pivot
			if not completed:
				# Restore the exact original datablock and transform, even if a tile failed
				# after transform_apply or after source polygons were removed.
				for obj in created:
					bpy.data.objects.remove(obj, do_unlink=True)
				for mesh in created_meshes:
					if mesh.users == 0:
						bpy.data.meshes.remove(mesh)
				current_mesh = mesh_object.data
				if current_mesh != original_mesh:
					mesh_object.data = original_mesh
				mesh_object.matrix_basis = original_basis
				if current_mesh != original_mesh and current_mesh.users == 0:
					bpy.data.meshes.remove(current_mesh)
				if transaction_mesh is not None and transaction_mesh != current_mesh and transaction_mesh.users == 0:
					bpy.data.meshes.remove(transaction_mesh)
				for obj in context.selected_objects:
					obj.select_set(False)
				for obj in original_selection:
					obj.select_set(True)
				context.view_layer.objects.active = original_active
				if original_mode != 'OBJECT':
					bpy.ops.object.mode_set(mode=original_mode)
			elif original_mesh.users == 0 and original_mesh.library is None and not original_mesh.use_fake_user:
				bpy.data.meshes.remove(original_mesh)



def make_work_mesh(mesh, keep):
	# Copies a mesh keeping only the polygons where keep is True, without any vertices or edges that aren't part of a kept face
	new_mesh = mesh.copy()
	new_mesh.name = mesh.name + "-work"
	bm = bmesh.new()
	try:
		bm.from_mesh(new_mesh)
		bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
		bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')
		bm.faces.ensure_lookup_table()
		faces = bm.faces
		bmesh.ops.delete(bm, geom=[faces[i] for i in np.flatnonzero(~keep).tolist()], context='FACES')
		bm.to_mesh(new_mesh)
	finally:
		bm.free()
	return new_mesh



def subset_mesh(mesh, keep, name):
	# Returns a new mesh containing only the polygons where keep is True (keep must contain one value per polygon, polygon order is preserved)
	new_mesh = mesh.copy()
	new_mesh.name = name
	bm = bmesh.new()
	try:
		bm.from_mesh(new_mesh)
		bm.faces.ensure_lookup_table()
		faces = bm.faces
		bmesh.ops.delete(bm, geom=[faces[i] for i in np.flatnonzero(~keep).tolist()], context='FACES')
		bm.to_mesh(new_mesh)
	finally:
		bm.free()
	return new_mesh



def remove_polygons(mesh, remove):
	# Removes the polygons where remove is True from a mesh in place (their unused vertices and edges go with them)
	bm = bmesh.new()
	try:
		bm.from_mesh(mesh)
		bm.faces.ensure_lookup_table()
		faces = bm.faces
		bmesh.ops.delete(bm, geom=[faces[i] for i in np.flatnonzero(remove).tolist()], context='FACES')
		bm.to_mesh(mesh)
	finally:
		bm.free()
	mesh.update()



def calculate_island_positions(mesh, weighted):
	# Returns one position per polygon: the centre of the connected island that polygon belongs to
	# Islands are groups of polygons that share vertices
	# Average: mean position of the island's vertices. Weighted: polygon centres weighted by polygon area.
	# Computed directly from the mesh data so shape keys and shared mesh data are left untouched.
	poly_count = len(mesh.polygons)
	vert_count = len(mesh.vertices)
	if poly_count == 0:
		return []
	
	coords = np.zeros(vert_count * 3, dtype=np.float64)
	mesh.vertices.foreach_get("co", coords)
	coords = coords.reshape(-1, 3)
	loop_starts = np.zeros(poly_count, dtype=np.int32)
	mesh.polygons.foreach_get("loop_start", loop_starts)
	loop_totals = np.zeros(poly_count, dtype=np.int32)
	mesh.polygons.foreach_get("loop_total", loop_totals)
	loop_verts = np.zeros(len(mesh.loops), dtype=np.int32)
	mesh.loops.foreach_get("vertex_index", loop_verts)
	
	# Union-find over vertices, joining every polygon's vertices together
	parent = list(range(vert_count))
	def find(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	poly_root_vert = loop_verts[loop_starts]
	for start, total in zip(loop_starts.tolist(), loop_totals.tolist()):
		root = find(int(loop_verts[start]))
		for v in loop_verts[start + 1:start + total].tolist():
			other = find(v)
			if other != root:
				parent[other] = root
	roots = np.array([find(i) for i in range(vert_count)], dtype=np.int64)
	poly_island = roots[poly_root_vert]
	
	if weighted:
		centers = np.zeros(poly_count * 3, dtype=np.float64)
		mesh.polygons.foreach_get("center", centers)
		centers = centers.reshape(-1, 3)
		areas = np.zeros(poly_count, dtype=np.float64)
		mesh.polygons.foreach_get("area", areas)
		weighted_sum = np.zeros((vert_count, 3), dtype=np.float64)
		weight_total = np.zeros(vert_count, dtype=np.float64)
		np.add.at(weighted_sum, poly_island, centers * areas[:, None])
		np.add.at(weight_total, poly_island, areas)
		# Zero-area islands fall back to the plain polygon centre average
		count_total = np.zeros(vert_count, dtype=np.float64)
		plain_sum = np.zeros((vert_count, 3), dtype=np.float64)
		np.add.at(plain_sum, poly_island, centers)
		np.add.at(count_total, poly_island, 1.0)
		valid = weight_total[poly_island] > 0.0
		result = np.where(valid[:, None], weighted_sum[poly_island] / np.where(valid, weight_total[poly_island], 1.0)[:, None], plain_sum[poly_island] / count_total[poly_island][:, None])
	else:
		# Only vertices that belong to a polygon contribute to an island
		used = np.unique(loop_verts)
		vert_sum = np.zeros((vert_count, 3), dtype=np.float64)
		vert_count_per_island = np.zeros(vert_count, dtype=np.float64)
		np.add.at(vert_sum, roots[used], coords[used])
		np.add.at(vert_count_per_island, roots[used], 1.0)
		result = vert_sum[poly_island] / vert_count_per_island[poly_island][:, None]
	
	return result



def meshkit_mesh_segment_preview(self, context):
	mesh_name = "meshkit_mesh_segment_preview_temp"
	
	# Remove the existing preview object and mesh data block if they exist
	# This builds and removes data directly (no operators), so edit mode meshes and undo history are never touched
	old_object = bpy.data.objects.get(mesh_name)
	if old_object is not None:
		bpy.data.objects.remove(old_object, do_unlink=True)
	old_mesh = bpy.data.meshes.get(mesh_name)
	if old_mesh is not None:
		bpy.data.meshes.remove(old_mesh)
	
	settings = context.scene.meshkit_settings
	
	# Stop now if the preview mesh is disabled
	if not settings.mesh_segment_show_preview:
		# Done
		return None
	
	# Set up local variables
	sizeX = settings.mesh_segment_tile_size[0]
	sizeY = settings.mesh_segment_tile_size[1]
	countX = settings.mesh_segment_tile_count[0]
	countY = settings.mesh_segment_tile_count[1]
	
	# Build a centred grid with one face per tile
	totalX = sizeX * countX
	totalY = sizeY * countY
	vertices = [
		(totalX * (x / countX - 0.5), totalY * (y / countY - 0.5), 0.0)
		for y in range(countY + 1)
		for x in range(countX + 1)
	]
	faces = [
		(y * (countX + 1) + x, y * (countX + 1) + x + 1, (y + 1) * (countX + 1) + x + 1, (y + 1) * (countX + 1) + x)
		for y in range(countY)
		for x in range(countX)
	]
	mesh = bpy.data.meshes.new(mesh_name)
	mesh.from_pydata(vertices, [], faces)
	mesh.update()
	
	# Create the preview object and link it directly to the scene without changing selection or the active object
	preview_object = bpy.data.objects.new(mesh_name, mesh)
	context.scene.collection.objects.link(preview_object)
	
	# Convert to wireframe and disable for rendering
	modifier = preview_object.modifiers.new(name="Wireframe", type='WIREFRAME')
	modifier.thickness = float(max(sizeX, sizeY)) * 0.05
	preview_object.hide_render = True
	
	# Done
	return None



###########################################################################
# UI rendering class

class MESHKIT_PT_mesh_segment(bpy.types.Panel):
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_category = "Launch"
	bl_order = 38
	bl_options = {'DEFAULT_CLOSED'}
	bl_label = "Segment Mesh"
	bl_idname = "MESHKIT_PT_mesh_segment"
	category_preference = "mesh_segment_category"
	
	@classmethod
	def poll(cls, context):
		return True
	
	def draw(self, context):
		try:
			settings = context.scene.meshkit_settings
			# Check if mesh object is selected
			if context.active_object and context.active_object.type == 'MESH' and len(context.active_object.data.polygons) > 0:
				button_title = "Create " + str(settings.mesh_segment_tile_count[0] * settings.mesh_segment_tile_count[1]) + " Segments"
				button_icon = "MESH_GRID"
			else:
				button_title = "Select Mesh"
				button_icon = "OUTLINER_DATA_MESH"
			
			# UI Layout
			layout = self.layout
			layout.use_property_decorate = False # No animation
			layout.use_property_split = True
			
			layout.prop(settings, 'mesh_segment_tile_size')
			layout.prop(settings, 'mesh_segment_tile_count')
			col = layout.column(align=True)
			col.prop(settings, 'mesh_segment_tile_bounds')
			col.prop(settings, 'mesh_segment_tile_segment')
			col.prop(settings, 'mesh_segment_tile_origin')
			layout.prop(settings, 'mesh_segment_show_preview')
			
			layout.operator(MESHKIT_OT_mesh_segment.bl_idname, text = button_title, icon = button_icon)
		
		except Exception as exc:
			print(str(exc) + " | Error in Mesh Kit Segment Mesh panel")



###########################################################################
# Registration

classes = (
	MESHKIT_OT_mesh_segment,
)

# Registered from the tab category set in the extension preferences
panels = [MESHKIT_PT_mesh_segment]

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
