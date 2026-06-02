# QGIS Spectral Training Data Tool

This project contains a QGIS Python script for collecting training data points directly from a raster image. The tool allows users to click on pixels, enter class names and class IDs, extract spectral band values, and save the results as a GeoPackage.

## Features

* Interactive point collection in QGIS
* Extracts spectral values from raster bands
* Supports classes such as trees, grass, water, soil, and built-up
* Checks training data quality using simple spectral rules
* Displays a spectral profile popup for each selected point
* Saves output training points to a GeoPackage file

## Requirements

* QGIS
* Python inside QGIS
* Matplotlib

## How to Use

1. Open QGIS.
2. Update the raster path and output GeoPackage path in the script.
3. Run the script in the QGIS Python Console.
4. Click on pixels in the map.
5. Enter the class name and class ID.
6. The tool saves each training point with spectral values and quality check results.

## Output

The script creates a GeoPackage containing training points with:

* Class ID
* Class name
* Spectral band values
* X and Y coordinates
* TD quality status
* TD quality reason

## Purpose

This tool helps prepare training data for remote sensing and land cover classification projects.
