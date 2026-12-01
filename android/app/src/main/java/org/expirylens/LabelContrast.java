// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens;

/** Remove gradual lighting changes, then thicken the dark dots of ink. */
public final class LabelContrast {
    private LabelContrast() {}

    public static int[] enhance(byte[] gray, int width, int height, boolean dotted) {
        int stride = width + 1;
        int[] sum = new int[stride * (height + 1)];
        for (int y = 0; y < height; y++) {
            int row = 0;
            for (int x = 0; x < width; x++) {
                row += gray[y * width + x] & 255;
                sum[(y + 1) * stride + x + 1] = sum[y * stride + x + 1] + row;
            }
        }
        int radius = Math.max(7, Math.min(24, Math.max(width,height) / 42));
        int[] ink = new int[gray.length];
        for (int y = 0; y < height; y++) {
            int top = Math.max(0,y-radius), bottom = Math.min(height,y+radius+1);
            for (int x = 0; x < width; x++) {
                int left = Math.max(0,x-radius), right = Math.min(width,x+radius+1);
                int area = (right-left)*(bottom-top);
                int mean = (sum[bottom*stride+right]-sum[top*stride+right]
                        -sum[bottom*stride+left]+sum[top*stride+left])/area;
                int difference = mean - (gray[y*width+x] & 255);
                if(dotted){
                    // A dot has brighter paper on opposing sides. A broad shadow
                    // or the edge of the food usually has it on only one side.
                    int step=Math.max(2,Math.min(6,Math.max(width,height)/160));
                    int x0=Math.max(0,x-step), x1=Math.min(width-1,x+step);
                    int y0=Math.max(0,y-step), y1=Math.min(height-1,y+step);
                    int center=gray[y*width+x]&255;
                    int horizontal=Math.min(gray[y*width+x0]&255,gray[y*width+x1]&255);
                    int vertical=Math.min(gray[y0*width+x]&255,gray[y1*width+x]&255);
                    int diag=Math.min(gray[y0*width+x0]&255,gray[y1*width+x1]&255);
                    int cross=Math.min(gray[y0*width+x1]&255,gray[y1*width+x0]&255);
                    int best=Math.max(horizontal,vertical), other=Math.max(diag,cross);
                    int second=Math.max(Math.min(best,other),
                        Math.max(Math.min(horizontal,vertical),Math.min(diag,cross)));
                    difference=Math.min(difference,second-center);
                }
                ink[y*width+x] = Math.min(255,Math.max(0,(difference-2)*(dotted?12:8)));
            }
        }
        int grow = dotted ? Math.max(1,Math.min(2,Math.max(width,height)/450)) : 0;
        int[] output = new int[gray.length];
        for(int y=0;y<height;y++) for(int x=0;x<width;x++){
            int darkest=ink[y*width+x];
            for(int j=Math.max(0,y-grow);j<=Math.min(height-1,y+grow);j++)
                for(int i=Math.max(0,x-grow);i<=Math.min(width-1,x+grow);i++)
                    darkest=Math.max(darkest,ink[j*width+i]);
            output[y*width+x] = 0xff000000 | (255-darkest)*0x010101;
        }
        return output;
    }
}
