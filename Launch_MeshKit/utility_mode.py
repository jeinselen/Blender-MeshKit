import bpy
import functools

###########################################################################
# Operator decorator that guarantees the active object's original mode is restored,
# even if the operator raises an exception or returns early after switching modes.
#
# Operators may still restore the mode themselves; restoring an already-matching mode is skipped.

def restore_mode(execute):
	@functools.wraps(execute)
	def wrapper(self, context):
		obj = context.active_object
		mode = obj.mode if obj is not None else None
		try:
			return execute(self, context)
		finally:
			# Only restore if the same object is still active (operators that intentionally change the active object are left alone)
			if obj is not None and context.active_object is obj and obj.mode != mode:
				try:
					bpy.ops.object.mode_set(mode=mode)
				except RuntimeError:
					pass
	return wrapper
