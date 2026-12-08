#include "care_ct_appliance.h"
#include <math.h>
care_ct_result_t care_ct_analyze(const float *samples,unsigned count,bool away,bool occupied){care_ct_result_t r={0};if(!samples||!count)return r;float sum=0,peak=0;for(unsigned i=0;i<count;i++){float a=fabsf(samples[i]);sum+=samples[i]*samples[i];if(a>peak)peak=a;}r.rms=sqrtf(sum/(float)count);r.peak_factor=r.rms>0?peak/r.rms:0;r.low_range=r.rms<1.0f;r.watts=r.rms*(r.low_range?45.0f:2200.0f);r.unattended_alert=away&&!occupied&&r.watts>30.0f&&r.peak_factor<2.1f;return r;}
