"""Use existing NovelOS timing and subtitle builder, without rendering."""
def from_clips(clips, asset_ids, srt_path):
    from novelos.libs.media.video import _timeline, build_srt
    if len(clips)!=len(asset_ids): raise ValueError('asset count mismatch')
    starts,_,total=_timeline(clips);build_srt(clips,srt_path)
    return total,[dict(asset=i,start=s,end=s+c.duration_sec) for c,i,s in zip(clips,asset_ids,starts)]
