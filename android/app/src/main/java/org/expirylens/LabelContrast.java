// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens;

/**
 * Turn a label crop into dark lettering on white paper: remove gradual lighting
 * changes, choose the polarity of the ink, optionally keep only dot-like marks
 * (dot-matrix and inkjet prints) and join the dots into strokes.
 */
public final class LabelContrast {
    /** Local contrast only. */
    public static final int PLAIN = 0;
    /** Dot-matrix print: keep marks with brighter paper on opposite sides, then thicken them. */
    public static final int DOTTED = 1;
    /** Like DOTTED, then close the gaps between the dots of the same stroke. */
    public static final int DOTTED_CLOSED = 2;

    private LabelContrast() {}

    private static int[] boxMean(int[] gray, int width, int height, int radius) {
        int stride = width + 1;
        long[] sum = new long[stride * (height + 1)];
        for (int y = 0; y < height; y++) {
            long row = 0;
            for (int x = 0; x < width; x++) {
                row += gray[y * width + x];
                sum[(y + 1) * stride + x + 1] = sum[y * stride + x + 1] + row;
            }
        }
        int[] mean = new int[gray.length];
        for (int y = 0; y < height; y++) {
            int top = Math.max(0, y - radius), bottom = Math.min(height, y + radius + 1);
            for (int x = 0; x < width; x++) {
                int left = Math.max(0, x - radius), right = Math.min(width, x + radius + 1);
                long area = (long) (right - left) * (bottom - top);
                mean[y * width + x] = (int) ((sum[bottom * stride + right] - sum[top * stride + right]
                        - sum[bottom * stride + left] + sum[top * stride + left]) / area);
            }
        }
        return mean;
    }

    /**
     * True when the lettering is darker than its surroundings. Printed text is the
     * strongest local deviation in the crop, so compare the darkest and the
     * brightest 0.5% of the differences from the local mean. The share of dark
     * pixels is not enough: a dim photo of black ink on yellow pasta is mostly dark.
     */
    static boolean darkInk(int[] gray, int[] mean) {
        int[] histogram = new int[511];
        for (int i = 0; i < gray.length; i++) histogram[gray[i] - mean[i] + 255]++;
        int tail = Math.max(1, gray.length / 200);
        int low = 0, seen = histogram[0];
        while (low < 510 && seen < tail) seen += histogram[++low];
        int high = 510;
        seen = histogram[510];
        while (high > 0 && seen < tail) seen += histogram[--high];
        return 255 - low >= high - 255;
    }

    /** Separable square max (dilation of the ink) or min (erosion) filter. */
    private static int[] filter(int[] values, int width, int height, int radius, boolean max) {
        if (radius <= 0) return values;
        int[] rows = new int[values.length];
        for (int y = 0; y < height; y++) {
            int base = y * width;
            for (int x = 0; x < width; x++) {
                int value = values[base + x];
                for (int i = Math.max(0, x - radius); i <= Math.min(width - 1, x + radius); i++)
                    value = max ? Math.max(value, values[base + i]) : Math.min(value, values[base + i]);
                rows[base + x] = value;
            }
        }
        int[] out = new int[values.length];
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < width; x++) {
                int value = rows[y * width + x];
                for (int j = Math.max(0, y - radius); j <= Math.min(height - 1, y + radius); j++)
                    value = max ? Math.max(value, rows[j * width + x]) : Math.min(value, rows[j * width + x]);
                out[y * width + x] = value;
            }
        }
        return out;
    }

    /** Returns ARGB pixels: black ink on white, whatever the polarity of the original. */
    public static int[] enhance(byte[] pixels, int width, int height, int mode) {
        if (mode < PLAIN || mode > DOTTED_CLOSED) throw new IllegalArgumentException("mode");
        if (width <= 0 || height <= 0 || pixels.length != width * height) throw new IllegalArgumentException("size");
        int[] gray = new int[pixels.length];
        for (int i = 0; i < gray.length; i++) gray[i] = pixels[i] & 255;
        int radius = Math.max(7, Math.min(24, Math.max(width, height) / 42));
        int[] mean = boxMean(gray, width, height, radius);
        if (!darkInk(gray, mean)) {
            // Light lettering (laser marks, white inkjet on dark film): work on the negative.
            for (int i = 0; i < gray.length; i++) {
                gray[i] = 255 - gray[i];
                mean[i] = 255 - mean[i];
            }
        }
        boolean dotted = mode != PLAIN;
        int step = Math.max(2, Math.min(6, Math.max(width, height) / 160));
        int[] ink = new int[gray.length];
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < width; x++) {
                int center = gray[y * width + x];
                int difference = mean[y * width + x] - center;
                if (dotted) {
                    // A dot has brighter paper on opposing sides. A broad shadow
                    // or the edge of the food usually has it on only one side.
                    int x0 = Math.max(0, x - step), x1 = Math.min(width - 1, x + step);
                    int y0 = Math.max(0, y - step), y1 = Math.min(height - 1, y + step);
                    int horizontal = Math.min(gray[y * width + x0], gray[y * width + x1]);
                    int vertical = Math.min(gray[y0 * width + x], gray[y1 * width + x]);
                    int diag = Math.min(gray[y0 * width + x0], gray[y1 * width + x1]);
                    int cross = Math.min(gray[y0 * width + x1], gray[y1 * width + x0]);
                    int best = Math.max(horizontal, vertical), other = Math.max(diag, cross);
                    int second = Math.max(Math.min(best, other),
                            Math.max(Math.min(horizontal, vertical), Math.min(diag, cross)));
                    difference = Math.min(difference, second - center);
                }
                ink[y * width + x] = Math.min(255, Math.max(0, (difference - 2) * (dotted ? 12 : 8)));
            }
        }
        if (dotted) {
            int grow = Math.max(1, Math.min(2, Math.max(width, height) / 450));
            ink = filter(ink, width, height, grow, true);
            if (mode == DOTTED_CLOSED) {
                // Closing: bridge the gaps between dots, then give back part of the thickness.
                ink = filter(ink, width, height, grow, true);
                ink = filter(ink, width, height, Math.max(1, grow - 1), false);
            }
        }
        int[] output = new int[gray.length];
        for (int i = 0; i < output.length; i++) output[i] = 0xff000000 | (255 - ink[i]) * 0x010101;
        return output;
    }
}
