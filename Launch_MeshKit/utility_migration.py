import bpy
from bpy.app.handlers import persistent

###########################################################################
# Migration of data created by Mesh Kit versions that used the old naming conventions (up to 0.3.x)
#
# Migrated when a .blend file is loaded (and once when the extension is enabled, for the current file):
# • Scene settings: Scene.mesh_kit_settings -> Scene.meshkit_settings (feature-prefixed property names)
# • Clipboard, preview, and temporary datablock names (MeshKitClipboard-MESH -> meshkit_clipboard_mesh, etc.)
# • Point Array custom mesh properties (MeshKit_Point_Grid_x -> meshkit_point_grid_x, etc.)
#
# The old settings group has to stay registered so Blender can still read the stored values.
# It is cleared from each scene after its values have been copied, making this safe to run repeatedly.
#
# Not migrated: panel category preferences (Blender provides no access to unregistered preference
# values) and the dynamic Edit Attribute / UV Mesh dropdown selections (they depend on the active object).

LEGACY_SETTINGS_NAME = "mesh_kit_settings"
SETTINGS_NAME = "meshkit_settings"

# Old property definitions, as (name, kind, ...) where kind is E(num), P(ointer to an object), S(tring), B(ool), I(nt), F(loat)
# Enums list their items and default, plus the stored numbers where those were not sequential (array_type)
# Scalar properties use length 0, vectors use their size
LEGACY_PROPERTIES = (
	('image_mesh_segmentation', "E", ('NONE', 'RECTILINEAR', 'CONTOUR', 'BOTH'), 'NONE'),
	('image_mesh_threshold', 'I', 0),
	('image_mesh_iterations', 'I', 0),
	('image_mesh_detail', 'I', 0),
	('image_mesh_sort', "E", ('LR_TD', 'RL_TD', 'LR_BU', 'RL_BU', 'OUT', 'IN', 'RANDOM'), 'LR_TD'),
	('image_mesh_seed', 'I', 0),
	('image_mesh_scale', 'I', 0),
	('image_mesh_alignment', "E", ('TOP_LEFT', 'TOP', 'TOP_RIGHT', 'LEFT', 'CENTER', 'RIGHT', 'BOTTOM_LEFT', 'BOTTOM', 'BOTTOM_RIGHT'), 'CENTER'),
	('edit_attribute_float_a', 'F', 0),
	('edit_attribute_float_b', 'F', 0),
	('edit_attribute_vector_a', 'F', 3),
	('edit_attribute_vector_b', 'F', 3),
	('edit_attribute_color_a', 'F', 4),
	('edit_attribute_color_b', 'F', 4),
	('edit_attribute_int_a', 'I', 0),
	('edit_attribute_int_b', 'I', 0),
	('edit_attribute_bool_a', 'B', 0),
	('edit_attribute_bool_b', 'B', 0),
	('edit_attribute_item_a', "P"),
	('edit_attribute_item_b', "P"),
	('edit_attribute_interpolation', "E", ('LINEAR', 'SMOOTH', 'SMOOTHER'), 'LINEAR'),
	('mesh_align_x', "E", ('X', '-', '0', '+'), 'X'),
	('mesh_align_y', "E", ('Y', '-', '0', '+'), 'Y'),
	('mesh_align_z', "E", ('Z', '-', '0', '+'), 'Z'),
	('projection_axis', "E", ('X', 'Y', 'Z'), 'X'),
	('projection_centre', 'F', 3),
	('projection_size', 'F', 3),
	('projection_space', "E", ('L', 'W'), 'L'),
	('projection_rotation', "E", ('+XY', '+YX', '-XY', '-YX'), '+XY'),
	('projection_flip', "E", ('1.0', '-1.0'), '1.0'),
	('projection_align', "E", ('0.5', '0.0'), '0.5'),
	('array_type', "E", ('GRID', 'GOLDEN', 'PACK', 'REC', 'TRI', 'TRIHEX', 'HEX', 'WALK', 'QR'), 'GRID', (0, 1, 2, 4, 5, 6, 7, 8, 10)),
	('scale_random', 'B', 0),
	('scale_minimum', 'F', 0),
	('scale_maximum', 'F', 0),
	('rotation_random', 'B', 0),
	('polyline', 'B', 0),
	('qr_string', "S"),
	('qr_error', "E", ('L', 'M', 'Q', 'H'), 'M'),
	('qr_invert', "E", ('FOREGROUND', 'BACKGROUND'), 'FOREGROUND'),
	('qr_output', "E", ('POINTS', 'POLYGONS'), 'POINTS'),
	('qr_corners', "E", ('MESH', 'POINT'), 'MESH'),
	('grid_count', 'I', 3),
	('grid_ground', 'B', 0),
	('golden_count', 'I', 0),
	('golden_fill', 'B', 0),
	('area_shape', "E", ('BOX', 'CYLINDER', 'SPHERE', 'HULL'), 'BOX'),
	('area_size', 'F', 3),
	('area_alignment', "E", ('CENTER', 'RADIUS'), 'CENTER'),
	('area_truncate', 'F', 0),
	('max_elements', 'I', 0),
	('max_failures', 'I', 0),
	('max_attempts', 'I', 0),
	('feedback_elements', "S"),
	('feedback_failures', "S"),
	('feedback_attempts', "S"),
	('feedback_time', "S"),
	('array_count', 'I', 2),
	('division_levels', 'I', 0),
	('division_percentage', 'F', 0),
	('walk_dimensions', "E", ('2D', '3D'), '3D'),
	('walk_directionality', 'F', 0),
	('walk_vector', 'F', 3),
	('walk_rotation', "E", ('RANDOM', 'AHEAD', 'BEHIND'), 'RANDOM'),
	('walk_decay', 'B', 0),
	('offset_position', "E", ('OBJECT', 'BOUNDING', 'CUSTOM', 'CURSOR'), 'OBJECT'),
	('offset_position_custom', 'F', 3),
	('offset_distance', 'F', 3),
	('tile_size', 'F', 2),
	('tile_count', 'I', 2),
	('tile_bounds', "E", ('IN', 'OUT'), 'OUT'),
	('tile_segment', "E", ('POLY', 'AVERAGE', 'WEIGHTED'), 'WEIGHTED'),
	('tile_origin', "E", ('ZERO', 'TILE', 'BOX', 'MEDIAN', 'MASS', 'VOLUME'), 'TILE'),
	('show_preview', 'B', 0),
	('uv_mesh_separator', "S"),
	('uv_mesh_weld_distance', 'F', 0),
	('vert_dimensions', "E", ('True', 'False'), 'True'),
	('vert_uniform', 'F', 0),
	('vert_xyz', 'F', 3),
	('uv_type', "E", ('DIV', 'VAL'), 'DIV'),
	('uv_dimensions', "E", ('True', 'False'), 'True'),
	('uv_div_uniform', 'I', 0),
	('uv_div', 'I', 2),
	('uv_val_uniform', 'F', 0),
	('uv_val', 'F', 2),
)

# Old property name -> new property name
RENAMED_PROPERTIES = {
	'projection_axis': 'uv_planar_axis',
	'projection_centre': 'uv_planar_centre',
	'projection_size': 'uv_planar_size',
	'projection_space': 'uv_planar_space',
	'projection_rotation': 'uv_planar_rotation',
	'projection_flip': 'uv_planar_flip',
	'projection_align': 'uv_planar_align',
	'array_type': 'point_array_type',
	'scale_random': 'point_array_scale_random',
	'scale_minimum': 'point_array_scale_minimum',
	'scale_maximum': 'point_array_scale_maximum',
	'rotation_random': 'point_array_rotation_random',
	'polyline': 'point_array_polyline',
	'qr_string': 'point_array_qr_string',
	'qr_error': 'point_array_qr_error',
	'qr_invert': 'point_array_qr_invert',
	'qr_output': 'point_array_qr_output',
	'qr_corners': 'point_array_qr_corners',
	'grid_count': 'point_array_grid_count',
	'grid_ground': 'point_array_grid_ground',
	'golden_count': 'point_array_golden_count',
	'golden_fill': 'point_array_golden_fill',
	'area_shape': 'point_array_area_shape',
	'area_size': 'point_array_area_size',
	'area_alignment': 'point_array_area_alignment',
	'area_truncate': 'point_array_area_truncate',
	'max_elements': 'point_array_max_elements',
	'max_failures': 'point_array_max_failures',
	'max_attempts': 'point_array_max_attempts',
	'feedback_elements': 'point_array_feedback_elements',
	'feedback_failures': 'point_array_feedback_failures',
	'feedback_attempts': 'point_array_feedback_attempts',
	'feedback_time': 'point_array_feedback_time',
	'array_count': 'point_array_count',
	'division_levels': 'point_array_division_levels',
	'division_percentage': 'point_array_division_percentage',
	'walk_dimensions': 'point_array_walk_dimensions',
	'walk_directionality': 'point_array_walk_directionality',
	'walk_vector': 'point_array_walk_vector',
	'walk_rotation': 'point_array_walk_rotation',
	'walk_decay': 'point_array_walk_decay',
	'offset_position': 'radial_offset_position',
	'offset_position_custom': 'radial_offset_position_custom',
	'offset_distance': 'radial_offset_distance',
	'tile_size': 'mesh_segment_tile_size',
	'tile_count': 'mesh_segment_tile_count',
	'tile_bounds': 'mesh_segment_tile_bounds',
	'tile_segment': 'mesh_segment_tile_segment',
	'tile_origin': 'mesh_segment_tile_origin',
	'show_preview': 'mesh_segment_show_preview',
	'vert_dimensions': 'vertex_quantize_dimensions',
	'vert_uniform': 'vertex_quantize_uniform',
	'vert_xyz': 'vertex_quantize_xyz',
	'uv_type': 'uv_quantize_type',
	'uv_dimensions': 'uv_quantize_dimensions',
	'uv_div_uniform': 'uv_quantize_div_uniform',
	'uv_div': 'uv_quantize_div',
	'uv_val_uniform': 'uv_quantize_val_uniform',
	'uv_val': 'uv_quantize_val',
}

# Enum values that changed, by new property name
CHANGED_ENUM_VALUES = {
	'vertex_quantize_dimensions': {'True': 'UNIFORM', 'False': 'SEPARATE'},
	'uv_quantize_dimensions': {'True': 'UNIFORM', 'False': 'SEPARATE'},
}

# Datablock renames: (bpy.data collection, old name, new name)
RENAMED_DATABLOCKS = (
	('meshes', 'MeshKitClipboard-MESH', 'meshkit_clipboard_mesh'),
	('curves', 'MeshKitClipboard-CURVE', 'meshkit_clipboard_curve'),
	('curves', 'MeshKitClipboard-SURFACE', 'meshkit_clipboard_surface'),
	('metaballs', 'MeshKitClipboard-META', 'meshkit_clipboard_meta'),
	('objects', 'MeshKitClipboard-TEMP', 'meshkit_clipboard_temp'),
	('objects', 'MeshKit-SegmentMeshPreview-TEMP', 'meshkit_mesh_segment_preview_temp'),
	('meshes', 'MeshKit-SegmentMeshPreview-TEMP', 'meshkit_mesh_segment_preview_temp'),
	('node_groups', 'MeshKit-StoreIslandAttributes-TEMP', 'meshkit_store_island_attributes_temp'),
)

# Temporary datablocks from earlier 0.4.x releases that are regenerated on demand, so they are removed instead of renamed
STALE_DATABLOCKS = (
	('objects', 'meshkit_segment_mesh_preview_temp'),
	('meshes', 'meshkit_segment_mesh_preview_temp'),
)

# Settings renamed after the meshkit_settings group was introduced (0.4.x): old name -> (new name, enum items by stored number or None)
# These are no longer registered, so the old values are read as raw stored values
RENAMED_CURRENT_SETTINGS = {
	'planar_uv_axis': ('uv_planar_axis', ('X', 'Y', 'Z')),
	'planar_uv_centre': ('uv_planar_centre', None),
	'planar_uv_size': ('uv_planar_size', None),
	'planar_uv_space': ('uv_planar_space', ('L', 'W')),
	'planar_uv_rotation': ('uv_planar_rotation', ('+XY', '+YX', '-XY', '-YX')),
	'planar_uv_flip': ('uv_planar_flip', ('1.0', '-1.0')),
	'planar_uv_align': ('uv_planar_align', ('0.5', '0.0')),
	'segment_mesh_tile_size': ('mesh_segment_tile_size', None),
	'segment_mesh_tile_count': ('mesh_segment_tile_count', None),
	'segment_mesh_tile_bounds': ('mesh_segment_tile_bounds', ('IN', 'OUT')),
	'segment_mesh_tile_segment': ('mesh_segment_tile_segment', ('POLY', 'AVERAGE', 'WEIGHTED')),
	'segment_mesh_tile_origin': ('mesh_segment_tile_origin', ('ZERO', 'TILE', 'BOX', 'MEDIAN', 'MASS', 'VOLUME')),
	'segment_mesh_show_preview': ('mesh_segment_show_preview', None),
}

# Custom mesh property renames
RENAMED_MESH_PROPERTIES = {
	'MeshKit_Point_Grid_x': 'meshkit_point_grid_x',
	'MeshKit_Point_Grid_y': 'meshkit_point_grid_y',
	'MeshKit_Point_Grid_z': 'meshkit_point_grid_z',
	'MeshKit_QR_string': 'meshkit_qr_string',
	'MeshKit_QR_error': 'meshkit_qr_error',
	'MeshKit_QR_size': 'meshkit_qr_size',
}



###########################################################################
# Legacy settings group (read-only definition used to access old stored values)

def build_legacy_settings_class():
	annotations = {}
	for definition in LEGACY_PROPERTIES:
		name, kind = definition[0], definition[1]
		if kind == 'E':
			numbers = definition[4] if len(definition) > 4 else range(len(definition[2]))
			annotations[name] = bpy.props.EnumProperty(items=[(item, item, "", "", number) for item, number in zip(definition[2], numbers)], default=definition[3])
		elif kind == 'P':
			annotations[name] = bpy.props.PointerProperty(type=bpy.types.Object)
		elif kind == 'S':
			annotations[name] = bpy.props.StringProperty()
		else:
			length = definition[2]
			if kind == 'B':
				annotations[name] = bpy.props.BoolProperty() if length == 0 else bpy.props.BoolVectorProperty(size=length)
			elif kind == 'I':
				annotations[name] = bpy.props.IntProperty() if length == 0 else bpy.props.IntVectorProperty(size=length)
			else:
				annotations[name] = bpy.props.FloatProperty() if length == 0 else bpy.props.FloatVectorProperty(size=length)
	cls = type("MESHKIT_PG_legacy_settings", (bpy.types.PropertyGroup,), {})
	cls.__annotations__ = annotations
	return cls

legacy_settings_class = build_legacy_settings_class()



###########################################################################
# Migration functions

def convert_setting_value(definition, value):
	"""Convert a stored value into the form of the new property. Raises ValueError for unusable values."""
	old_name, kind = definition[0], definition[1]
	new_name = RENAMED_PROPERTIES.get(old_name, old_name)
	if kind == 'E':
		if isinstance(value, int):
			# Raw stored enums are numbers
			numbers = definition[4] if len(definition) > 4 else range(len(definition[2]))
			value = dict(zip(numbers, definition[2]))[value]
		return CHANGED_ENUM_VALUES.get(new_name, {}).get(value, value)
	if kind in 'BIF' and definition[2] > 0:
		return tuple(value)
	return value

def migrate_scene_settings(scene):
	"""Copy old scene settings to the new settings group, then clear the old values. Returns the number of values copied."""
	# Linked (library) scenes can't be written to
	if scene.library is not None:
		return 0
	settings = getattr(scene, SETTINGS_NAME, None)
	if settings is None:
		return 0
	count = 0

	# Values written by the old registered property group (Blender 5.0+ files, and any file when running in Blender 4.x)
	if scene.is_property_set(LEGACY_SETTINGS_NAME):
		legacy = getattr(scene, LEGACY_SETTINGS_NAME)
		for definition in LEGACY_PROPERTIES:
			old_name = definition[0]
			if not legacy.is_property_set(old_name):
				continue
			try:
				value = convert_setting_value(definition, getattr(legacy, old_name))
				setattr(settings, RENAMED_PROPERTIES.get(old_name, old_name), value)
				count += 1
			except (TypeError, ValueError, KeyError, AttributeError) as e:
				print(f"Mesh Kit migration: could not convert scene setting '{old_name}' ({e})")
		scene.property_unset(LEGACY_SETTINGS_NAME)

	# Values stored as plain custom properties (files saved by Blender 4.x and opened in Blender 5.0+, which no longer maps these to registered properties)
	if LEGACY_SETTINGS_NAME in scene.keys():
		raw = scene[LEGACY_SETTINGS_NAME]
		if hasattr(raw, 'keys'):
			for definition in LEGACY_PROPERTIES:
				old_name = definition[0]
				if old_name not in raw.keys():
					continue
				try:
					value = convert_setting_value(definition, raw[old_name])
					setattr(settings, RENAMED_PROPERTIES.get(old_name, old_name), value)
					count += 1
				except (TypeError, ValueError, KeyError, AttributeError) as e:
					print(f"Mesh Kit migration: could not convert scene setting '{old_name}' ({e})")
		del scene[LEGACY_SETTINGS_NAME]

	# Values stored under property names from earlier 0.4.x releases
	for old_name, (new_name, enum_items) in RENAMED_CURRENT_SETTINGS.items():
		if old_name not in settings.keys():
			continue
		try:
			value = settings[old_name]
			if not settings.is_property_set(new_name):
				if settings.bl_rna.properties[new_name].type == 'BOOLEAN':
					value = bool(value)
				elif enum_items is not None:
					value = enum_items[value] if isinstance(value, int) else value
				elif hasattr(value, 'to_list'):
					value = tuple(value.to_list())
				elif hasattr(value, '__len__') and not isinstance(value, str):
					value = tuple(value)
				setattr(settings, new_name, value)
				count += 1
		except (TypeError, ValueError, KeyError, IndexError, AttributeError) as e:
			print(f"Mesh Kit migration: could not convert scene setting '{old_name}' ({e})")
		del settings[old_name]
	return count

def migrate_datablock_names():
	"""Rename datablocks that use the old naming conventions, unless the new name is already taken."""
	count = 0
	for collection_name, old_name, new_name in RENAMED_DATABLOCKS:
		collection = getattr(bpy.data, collection_name, None)
		if collection is None or old_name not in collection or new_name in collection:
			continue
		if collection[old_name].library is not None:
			continue
		collection[old_name].name = new_name
		count += 1
	return count

def remove_stale_datablocks():
	"""Remove temporary datablocks that were renamed and are recreated when needed."""
	count = 0
	for collection_name, name in STALE_DATABLOCKS:
		collection = getattr(bpy.data, collection_name, None)
		if collection is None or name not in collection:
			continue
		item = collection[name]
		if item.library is not None:
			continue
		collection.remove(item)
		count += 1
	return count

def migrate_mesh_properties():
	"""Rename custom mesh properties that use the old naming conventions."""
	count = 0
	for mesh in bpy.data.meshes:
		# Linked (library) meshes can't be written to
		if mesh.library is not None:
			continue
		for old_name, new_name in RENAMED_MESH_PROPERTIES.items():
			if old_name in mesh.keys():
				if new_name not in mesh.keys():
					mesh[new_name] = mesh[old_name]
				del mesh[old_name]
				count += 1
	return count

def migrate_file():
	"""Run all migrations on the current .blend data. Returns a summary count."""
	total = 0
	for scene in bpy.data.scenes:
		total += migrate_scene_settings(scene)
	total += migrate_datablock_names()
	total += remove_stale_datablocks()
	total += migrate_mesh_properties()
	if total > 0:
		print(f"Mesh Kit: migrated {total} items from the previous naming conventions")
	return total

@persistent
def migrate_on_load(filepath):
	migrate_file()

def migrate_on_enable():
	# Data access is restricted while an extension is registering, so migration of the already open file is deferred
	migrate_file()
	return None



###########################################################################
# Registration

classes = (legacy_settings_class,)

def register():
	for cls in classes:
		bpy.utils.register_class(cls)
	setattr(bpy.types.Scene, LEGACY_SETTINGS_NAME, bpy.props.PointerProperty(type=legacy_settings_class))
	bpy.app.handlers.load_post.append(migrate_on_load)
	bpy.app.timers.register(migrate_on_enable, first_interval=0.1)

def unregister():
	if bpy.app.timers.is_registered(migrate_on_enable):
		bpy.app.timers.unregister(migrate_on_enable)
	if migrate_on_load in bpy.app.handlers.load_post:
		bpy.app.handlers.load_post.remove(migrate_on_load)
	delattr(bpy.types.Scene, LEGACY_SETTINGS_NAME)
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
