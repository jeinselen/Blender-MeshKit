# Launch Mesh Kit — Blender Geometry Editing

![3D render of an abstract M-shaped logo made up of blocks with some rounded corners in soft purple, text in the image reads Mesh Kit from the Mograph team at Launch by NTT DATA](images/MeshKit.jpg)

Collection of mesh and UV creation and editing tools for Blender 5.2+

## Features:

- ### Copy Paste

  - Stores geometry in a project-specific clipboard for easy copy/paste between mesh or curve objects

    ![Screenshot-CopyPaste](images/Screenshot-CopyPaste.png)

- ### Edit Attribute

  - Creates and edits mesh or curves attributes in Edit Mode, applying constant values or gradients (with linear, smooth, or smoother interpolation) across the selection, plus a helper to convert legacy curves to the Curves object type

- ### Mesh Align

  - Shifts an object's geometry relative to its origin, aligning the bounding box to the negative, centre, or positive side of each axis independently

- ### Image Mesh

  - Imports one or more images as individually managed mesh objects, with rectilinear, contour, or combined alpha-based segmentation
  - Re-import existing objects with new settings or replace source image while preserving materials
  - Stores each source filepath as a visible, editable `Image Mesh Source` object custom property
  - Uses a shared, customisable shader node group across unique per-image materials

- ### Planar UV

  - Projects UV coordinates from a specified axis using numerical scale inputs for repeatability

    ![Screenshot-PlanarUV](images/Screenshot-PlanarUV.png)

- ### Point Array

  - Generates vertex point arrays in various patterns, including cubic grid, golden spiral, poisson packing, rectangle, triangle, tri-hex, hexagon, random walk, and QR code using any text string

    ![Screenshot-PointArray](images/Screenshot-PointArray.png)

- ### Radial Offset

  - Offsets vertices using radial coordinates, useful for increasing radial scales by a specified distance

    ![Screenshot-RadialOffset](images/Screenshot-RadialOffset.png)

- ### Segment Mesh

  - Breaks up large contiguous meshes into chunks, useful for partitioning maps for use in game engines

    ![Screenshot-SegmentMesh](images/Screenshot-SegmentMesh.png)

- ### UV Mesh

  - Bake the selected UV map of an evaluated mesh (including Geometry Nodes mapping) into a static mesh object (useful for debugging or exporting SVG data with [Delivery Kit I/O](https://github.com/jeinselen/Blender-DeliveryKit))

- ### Vertex Quantize

  - Snaps vertices to customisable XYZ steps

    ![Screenshot-VertexQuantize](images/Screenshot-VertexQuantize.png)



## Changelog:

### 0.4.x — Naming convention pass

Operators now follow `meshkit.<feature>_<action>`. Operator and panel renames can't be migrated automatically, so user keymaps, Quick Favorites, scripts, and panel collapse state that reference the old names need to be updated. Scene settings from earlier 0.4.x files are migrated, but the `uv_planar_category`, `mesh_segment_category`, and `mesh_clipboard_category` preferences reset to their defaults.

| Old operator | New operator |
| --- | --- |
| `meshkit.create_point_grid` | `meshkit.point_array_grid` |
| `meshkit.create_point_golden` | `meshkit.point_array_golden` |
| `meshkit.create_point_pack` | `meshkit.point_array_pack` |
| `meshkit.create_point_rectangle` | `meshkit.point_array_rectangle` |
| `meshkit.create_point_triangle` | `meshkit.point_array_triangle` |
| `meshkit.create_point_trihex` | `meshkit.point_array_trihex` |
| `meshkit.create_point_hexagon` | `meshkit.point_array_hexagon` |
| `meshkit.create_point_walk` | `meshkit.point_array_walk` |
| `meshkit.create_point_qr` | `meshkit.point_array_qr` |
| `meshkit.attribute_add` | `meshkit.edit_attribute_add` |
| `meshkit.attribute_apply_constant` | `meshkit.edit_attribute_apply_constant` |
| `meshkit.attribute_apply_gradient` | `meshkit.edit_attribute_apply_gradient` |
| `meshkit.convert_legacy_curve_to_curves` | `meshkit.edit_attribute_convert_legacy_curve` |
| `meshkit.copy` | `meshkit.mesh_clipboard_copy` |
| `meshkit.paste` | `meshkit.mesh_clipboard_paste` |
| `meshkit.uv_planar_projection` | `meshkit.uv_planar_project` |
| `meshkit.uv_load_selection` | `meshkit.uv_planar_load_selection` |
| `meshkit.segment_mesh` | `meshkit.mesh_segment` |



## Installation via Extensions Platform:

- Go to Blender Preferences > Get Extensions > Repositories > **＋** > Add Remote Repository
- Set the URL to `https://jeinselen.github.io/Launch-Blender-Extensions/index.json`
- Enable `Check for Updates on Start`
- Filter the available extensions for "Launch" and install as needed



## Installation via Drag-and-Drop:

- Click and drag one of the file links from the [repository list page](https://jeinselen.github.io/Launch-Blender-Extensions/) into Blender



## Installation via Download:

- Download the .zip file
- Drag-and-drop the file into Blender

These latter two methods will not connect to the centralised repository here on GitHub and updates will not be automatically available. If you don't need easy updates, don't want GitHub servers to be pinged when you start up Blender, or would just like to try some extensions without adding yet another repository to your Blender settings, this is the option for you.



## Notes:

Software is provided as-is with no warranty or provision of suitability. These are internal tools and are shared because we want to support an open community. Bug reports are welcomed, but we cannot commit to fixing or adding features. Not all features may be actively maintained, as they're updated on an as-needed basis.
