from qgis.PyQt.QtWidgets import (
    QInputDialog, QMessageBox, QDialog, QVBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton
)
from qgis.PyQt.QtCore import QVariant, Qt
from qgis.gui import QgsMapToolEmitPoint
from qgis.core import (
    QgsProject, QgsRasterLayer, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsPointXY, QgsFields, QgsField, QgsVectorFileWriter, QgsWkbTypes
)
from qgis.utils import iface
import os

# =========================================================
# USER SETTINGS
# =========================================================
RASTER_PATH = r"C:\Users\Sindhuja.Achutuni\Documents\OBIA\Austin\Austin_2020_L30\Raw_Images\HLS.L30.T14RNU.2020103T170237.v2.0.B_stack_raster.tif"
OUTPUT_GPKG = r"C:\Users\Sindhuja.Achutuni\Documents\OBIA\Austin\Austin_2020_L30\Training_Data\training_points_new.gpkg"
LAYER_NAME = "training_points"
MAX_POINTS = 75

# =========================================================
# OPTIONAL PLOTTING SUPPORT
# =========================================================
try:
    import matplotlib
    matplotlib.use("Qt5Agg")
    from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
    from matplotlib.figure import Figure
    HAS_MPL = True
except ImportError:
    HAS_MPL = False
    print("matplotlib not found. Spectral plot will not be shown.")

# =========================================================
# CLASS ALIAS MAP
# =========================================================
CLASS_ALIAS_MAP = {
    "trees": ["t", "tr", "tree", "trees", "forest", "f", "tree cover"],
    "grass": ["g", "gr", "grass", "grassland", "crop", "crops", "cropland", "herbaceous"],
    "water": ["w", "wa", "water", "river", "lake", "pond", "stream"],
    "soil": ["s", "so", "soil", "bare soil", "bareground", "bare ground", "sand", "fallow"],
    "built-up": ["b", "bu", "builtup", "built-up", "urban", "road", "roads", "impervious", "settlement"],
}

# =========================================================
# HELPER FUNCTIONS
# =========================================================
def normalize_class_name(class_name):
    raw = class_name.strip().lower()
    for canonical, aliases in CLASS_ALIAS_MAP.items():
        if raw == canonical:
            return canonical
        if raw in [a.lower() for a in aliases]:
            return canonical
    return raw

def check_td_quality(class_name, values):
    """
    Flexible TD quality check for HLS-style stack:
      Band 1 = Blue
      Band 2 = Green
      Band 3 = Red
      Band 5 = NIR
    Returns:
      normalized_class, td_status, td_reason
    """
    cls = normalize_class_name(class_name)

    blue = values[0] if len(values) >= 1 else None
    green = values[1] if len(values) >= 2 else None
    red = values[2] if len(values) >= 3 else None
    band4 = values[3] if len(values) >= 4 else None
    nir = values[4] if len(values) >= 5 else None
    band6 = values[5] if len(values) >= 6 else None

    if red is None or nir is None:
        return cls, "Review", "Could not detect Red or NIR clearly."

    # Trees
    if cls == "trees":
        if nir > red:
            return cls, "Likely correct", "Tree-like pattern: NIR is generally higher than Red."
        elif band6 is not None and band6 > red:
            return cls, "Review", "Possible trees, but vegetation signal is weak."
        else:
            return cls, "Suspicious", "Trees usually show NIR higher than Red."

    # Grass
    if cls == "grass":
        if nir > red and band6 is not None and nir <= band6 and (nir - red) > 0.03:
            return cls, "Likely correct", "Grass-like pattern: NIR is clearly higher than Red."
        elif nir > red:
            return cls, "Review", "Possible grass, but vegetation contrast is weak."
        else:
            return cls, "Suspicious", "Grass usually shows NIR higher than Red."

    # Water
    if cls == "water":
        lower_than_visible = 0
        if blue is not None and nir < blue:
            lower_than_visible += 1
        if green is not None and nir < green:
            lower_than_visible += 1
        if red is not None and nir < red:
            lower_than_visible += 1

        if lower_than_visible >= 2:
            return cls, "Likely correct", "Water-like pattern: NIR is generally lower than most visible bands."
        elif lower_than_visible == 1:
            return cls, "Review", "Possible water, but contrast is weak."
        else:
            return cls, "Suspicious", "Water usually has lower NIR than visible bands."

    # Soil
    if cls == "soil":
        if red is not None and nir is not None and (nir - red) <= 0.03 and band6 is not None and band6 >= nir:
            return cls, "Likely correct", "Soil-like moderate increasing pattern."
        elif nir > red:
            return cls, "Review", "Possible soil, but it also shows some vegetation-like response."
        else:
            return cls, "Review", "Possible soil, but pattern is not very clear."

    # Built-up
    if cls == "built-up":
        if nir > red and green is not None and nir > green:
            return cls, "Review", "Possible built-up, but shows some vegetation-like response."
        else:
            return cls, "Likely correct", "No strong vegetation-like spectral rise detected."

    return cls, "Review", "No specific flexible rule defined for this class."

# =========================================================
# SPECTRAL POPUP WINDOW
# =========================================================
class SpectralPopup(QDialog):
    def __init__(self, band_values, cls, td_status, td_reason, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Spectral Signature Check")
        self.setMinimumSize(900, 500)

        layout = QVBoxLayout()

        info = QLabel(
            f"Class: {cls}\n"
            f"TD Check: {td_status}\n"
            f"Reason: {td_reason}"
        )
        layout.addWidget(info)

        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["Band", "Value"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setRowCount(len(band_values))
        for i, v in enumerate(band_values, start=1):
            table.setItem(i - 1, 0, QTableWidgetItem(f"Band {i}"))
            table.setItem(i - 1, 1, QTableWidgetItem(str(round(v, 4)) if v is not None else "NoData"))
        layout.addWidget(table)

        if HAS_MPL:
            fig = Figure(figsize=(6, 3))
            canvas = FigureCanvas(fig)
            ax = fig.add_subplot(111)
            x = list(range(1, len(band_values) + 1))
            y = [v if v is not None else float("nan") for v in band_values]
            ax.plot(x, y, marker="o")
            ax.set_xticks(x)
            ax.set_xticklabels([f"B{i}" for i in x])
            ax.set_xlabel("Band")
            ax.set_ylabel("Value")
            ax.set_title("Spectral Profile")
            ax.grid(True, linestyle="--", alpha=0.4)
            fig.tight_layout()
            layout.addWidget(canvas)

        btn = QPushButton("OK")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn)

        self.setLayout(layout)

# =========================================================
# LOAD RASTER
# =========================================================
raster_layer = QgsRasterLayer(RASTER_PATH, "input_raster")
if not raster_layer.isValid():
    raise Exception("Raster is not valid. Check RASTER_PATH.")

QgsProject.instance().addMapLayer(raster_layer)
provider = raster_layer.dataProvider()
band_count = provider.bandCount()

# =========================================================
# CREATE OUTPUT TRAINING LAYER IF IT DOES NOT EXIST
# =========================================================
if not os.path.exists(OUTPUT_GPKG):
    fields = QgsFields()
    fields.append(QgsField("class_id", QVariant.Int))
    fields.append(QgsField("class_name", QVariant.String))
    fields.append(QgsField("td_status", QVariant.String))
    fields.append(QgsField("td_reason", QVariant.String))

    # save coordinate fields too
    fields.append(QgsField("x", QVariant.Double))
    fields.append(QgsField("y", QVariant.Double))

    # save band values too
    for i in range(1, band_count + 1):
        fields.append(QgsField(f"band_{i}", QVariant.Double))

    writer = QgsVectorFileWriter(
        OUTPUT_GPKG,
        "UTF-8",
        fields,
        QgsWkbTypes.Point,
        raster_layer.crs(),
        "GPKG"
    )
    del writer

# =========================================================
# LOAD TRAINING LAYER
# =========================================================
training_layer = QgsVectorLayer(f"{OUTPUT_GPKG}|layername={LAYER_NAME}", LAYER_NAME, "ogr")
if not training_layer.isValid():
    training_layer = QgsVectorLayer(OUTPUT_GPKG, LAYER_NAME, "ogr")

if not training_layer.isValid():
    raise Exception("Training output layer could not be loaded.")

QgsProject.instance().addMapLayer(training_layer)

# =========================================================
# CLICK TOOL
# =========================================================
class TrainingClickTool(QgsMapToolEmitPoint):
    def __init__(self, canvas, raster_layer, training_layer):
        super().__init__(canvas)
        self.canvas = canvas
        self.raster_layer = raster_layer
        self.training_layer = training_layer
        self.provider = raster_layer.dataProvider()
        self.count = 0

    def canvasReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return

        if self.count >= MAX_POINTS:
            QMessageBox.information(None, "Done", f"Reached maximum of {MAX_POINTS} points.")
            return

        point = self.toMapCoordinates(event.pos())

        # Extract band values
        band_values = []
        for b in range(1, self.provider.bandCount() + 1):
            val, ok = self.provider.sample(QgsPointXY(point), b)
            band_values.append(val if ok else None)

        # Ask class name
        cls_name, ok = QInputDialog.getText(None, "Class Name", "Enter class name:")
        if not ok or not cls_name.strip():
            return
        cls_name = cls_name.strip()

        # Ask class ID
        cls_id, ok = QInputDialog.getInt(None, "Class ID", "Enter class ID:")
        if not ok:
            return

        # TD check
        cls_norm, td_status, td_reason = check_td_quality(cls_name, band_values)

        # Show popup
        dlg = SpectralPopup(band_values, cls_norm, td_status, td_reason, iface.mainWindow())
        dlg.exec()

        # Save feature
        self.training_layer.startEditing()

        feat = QgsFeature(self.training_layer.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(point)))

        feat["class_id"] = cls_id
        feat["class_name"] = cls_norm
        feat["td_status"] = td_status
        feat["td_reason"] = td_reason
        feat["x"] = float(point.x())
        feat["y"] = float(point.y())

        for i, val in enumerate(band_values, start=1):
            field_name = f"band_{i}"
            if field_name in [f.name() for f in self.training_layer.fields()]:
                feat[field_name] = float(val) if val is not None else None

        self.training_layer.addFeature(feat)
        self.training_layer.commitChanges()
        self.training_layer.updateExtents()
        self.training_layer.triggerRepaint()

        self.count += 1

        print(f"[{self.count}/{MAX_POINTS}] Saved training point")
        print(f"Class input: {cls_name}")
        print(f"Normalized class: {cls_norm}")
        print(f"TD check: {td_status} | {td_reason}")
        for i, v in enumerate(band_values, start=1):
            print(f"Band {i} = {v}")

# =========================================================
# START TOOL
# =========================================================
tool = TrainingClickTool(iface.mapCanvas(), raster_layer, training_layer)
iface.mapCanvas().setMapTool(tool)

print("Interactive training-data collection started.")
print("Click a pixel to collect training data + spectral info.")
print(f"Maximum points: {MAX_POINTS}")
print("For each click, enter:")
print("- class name (grass, soil, trees, water, built-up)")
print("- class ID (numeric, for example 1,2,3,4,5)")