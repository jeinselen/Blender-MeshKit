import numpy as np

###########################################################################
# Vertex coordinate helpers that respect shape keys
#
# On meshes with shape keys, writing to `mesh.vertices[].co` in Object Mode is reverted from the Basis key
# These helpers read from and write to the active shape key instead (and keep the mesh vertices in sync when that key is the Basis)
# Call only while the object is in Object Mode so Edit Mode changes have already been written back to the mesh

def get_target_key(obj):
	# The shape key that vertex edits should land on, or None for meshes without shape keys
	shape_keys = obj.data.shape_keys
	if shape_keys is None or not shape_keys.key_blocks:
		return None
	return obj.active_shape_key or shape_keys.reference_key


def read_coordinates(obj):
	# Returns an (N, 3) float array of the coordinates that edits should start from
	mesh = obj.data
	count = len(mesh.vertices)
	coords = np.empty(count * 3, dtype=np.float32)
	key = get_target_key(obj)
	if key is not None and len(key.data) == count:
		key.data.foreach_get("co", coords)
	else:
		mesh.vertices.foreach_get("co", coords)
	return coords.reshape((count, 3))


def write_coordinates(obj, coords):
	# Writes an (N, 3) float array back to the active shape key (and the mesh vertices when it's the Basis or there are no shape keys)
	mesh = obj.data
	flat = np.ascontiguousarray(coords, dtype=np.float32).reshape(-1)
	key = get_target_key(obj)
	if key is not None and len(key.data) == len(mesh.vertices):
		key.data.foreach_set("co", flat)
		if key == mesh.shape_keys.reference_key:
			mesh.vertices.foreach_set("co", flat)
	else:
		mesh.vertices.foreach_set("co", flat)
	mesh.update()


def translate_all(obj, offset):
	# Moves the mesh vertices and every shape key by the same local-space offset
	mesh = obj.data
	count = len(mesh.vertices)
	delta = np.tile(np.asarray(offset, dtype=np.float32), count)
	
	coords = np.empty(count * 3, dtype=np.float32)
	mesh.vertices.foreach_get("co", coords)
	mesh.vertices.foreach_set("co", coords + delta)
	
	if mesh.shape_keys:
		for key in mesh.shape_keys.key_blocks:
			if len(key.data) != count:
				continue
			key.data.foreach_get("co", coords)
			key.data.foreach_set("co", coords + delta)
	mesh.update()
