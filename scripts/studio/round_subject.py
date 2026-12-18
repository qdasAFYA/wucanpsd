"""Reject inward mask notches for the smooth, convex outline of a bowl or plate."""
import re
def tidy_contour(name,points,width,height):
    if not re.search('碗|圆盘|餐盘|汤盆',name) or not 1.15<width/height<2.7: return points
    def area(poly):
        return .5*abs(sum(x*v-y*u for (x,y),(u,v) in zip(poly,poly[1:]+poly[:1])))
    def half(sequence):
        result=[]
        for p in sequence:
            while len(result)>=2:
                a,b=result[-2:]
                if (b[0]-a[0])*(p[1]-a[1])>(b[1]-a[1])*(p[0]-a[0]):break
                result.pop()
            result.append(p)
        return result[:-1]
    vertices=sorted(set(points))
    hull=half(vertices) + half(reversed(vertices))
    if len(hull)>7 and .53*width*height<area(points) and area(hull)<=1.09*area(points):
        return hull
    return points
