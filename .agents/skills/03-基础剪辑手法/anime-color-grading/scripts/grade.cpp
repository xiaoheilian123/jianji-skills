// 33^3 BGR cube. Fourth component gates local luma contrast, especially on skin.
#include <immintrin.h>
#include <cmath>
static inline __m128 lerp(__m128 a,__m128 b,float w) {
    return _mm_fmadd_ps(_mm_sub_ps(b,a),_mm_set1_ps(w),a);
}
static inline __m128 plane(const float *q,float wb,float wg) {
    return lerp(lerp(_mm_loadu_ps(q),_mm_loadu_ps(q+4),wb),
                lerp(_mm_loadu_ps(q+132),_mm_loadu_ps(q+136),wb),wg);
}
static inline float soft(float x, float cap) {
    return x/std::sqrt(1.f+(x/cap)*(x/cap));
}
extern "C" __declspec(dllexport) void grade(unsigned char *data,const float *lut,int count,
    const unsigned char *y,const unsigned char *near,const unsigned char *middle,
    const unsigned char *farfield,float sharp,float texture,float haze) {
    unsigned int s=716891u;
    const __m128 round=_mm_set1_ps(.5f);
    for(int i=0;i<count;i++,data+=3) {
        const int b=data[0],g=data[1],r=data[2];
        const float *l=lut+4*((b>>3)+33*(g>>3)+1089*(r>>3));
        const float wb=(b&7)*.125f, wg=(g&7)*.125f, wr=(r&7)*.125f;
        const __m128 color=lerp(plane(l,wb,wg),plane(l+4356,wb,wg),wr);
        const float gate=_mm_cvtss_f32(_mm_shuffle_ps(color,color,255));
        float detail=sharp*soft(y[i]-near[i],17.f)+texture*soft(near[i]-middle[i],23.f)
                    +haze*soft(middle[i]-farfield[i],30.f);
        // Fixed spatial dither, zero inter-frame noise, a single final quantisation.
        s^=s<<13;s^=s>>17;s^=s<<5;
        float bias=(float(s&65535u)/65536.f-.5f)*.87f;
        __m128 v=_mm_add_ps(round,_mm_add_ps(color,_mm_set1_ps(detail*gate+bias)));
        __m128i c=_mm_cvttps_epi32(v);
        c=_mm_packs_epi32(c,c);c=_mm_packus_epi16(c,c);
        int pixel=_mm_cvtsi128_si32(c);
        data[0]=(unsigned char)pixel;data[1]=(unsigned char)(pixel>>8);data[2]=(unsigned char)(pixel>>16);
    }
}
