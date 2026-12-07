// Exact existence test for contiguous token spans, >=12 tokens on BOTH sides,
// with Levenshtein distance <= floor(max(lengths)/5). No model inference.
using System;
using System.Collections.Generic;

public static class TokenNearMatch {
  public static int WholeDistance(int[] a,int[] b) {
    return Distance(a,0,a.Length,b,0,b.Length,Math.Max(a.Length,b.Length));
  }
  public sealed class Witness {
    public int ReferenceStart, ReferenceEnd, OutputStart, OutputEnd, Distance;
  }
  static Witness Hit(int s,int r,int start,int end,int distance) {
    return new Witness { ReferenceStart=s, ReferenceEnd=s+r,
      OutputStart=start, OutputEnd=end, Distance=distance };
  }
  static int Distance(int[] a,int s,int r,int[] b,int t,int n,int cap) {
    if(Math.Abs(r-n)>cap)return cap+1;
    int[] prev=new int[n+1],cur=new int[n+1];
    for(int j=0;j<=n;j++)prev[j]=j;
    for(int i=1;i<=r;i++) {
      cur[0]=i;
      for(int j=1;j<=n;j++)cur[j]=Math.Min(prev[j-1]+(a[s+i-1]==b[t+j-1]?0:1),Math.Min(prev[j]+1,cur[j-1]+1));
      var tmp=prev;prev=cur;cur=tmp;
    }
    return prev[n];
  }
  public static Witness Find(int[] a,int[] b) {
    int m=a.Length,n=b.Length;
    if(m<12||n<12)return null;
    var grams=new Dictionary<string,List<int>>();
    for(int j=0;j+2<n;j++) {
      string k=b[j]+","+b[j+1]+","+b[j+2];
      if(!grams.ContainsKey(k))grams[k]=new List<int>();
      grams[k].Add(j);
    }
    // Every qualifying short alignment has an unchanged three-token run.
    // Its displacement is bounded by the total number of edits (at most 3).
    for(int s=0;s+12<=m;s++)for(int r=12;r<=14&&s+r<=m;r++) {
      var starts=new HashSet<int>();
      for(int q=0;q+2<r;q++) {
        List<int> positions;
        if(!grams.TryGetValue(a[s+q]+","+a[s+q+1]+","+a[s+q+2],out positions))continue;
        foreach(int p in positions)for(int d=-3;d<=3;d++)if(p-q+d>=0&&p-q+d+12<=n)starts.Add(p-q+d);
      }
      foreach(int start in starts)for(int length=12;length<=r*5/4&&start+length<=n;length++) {
        int cap=Math.Max(r,length)/5;
        int distance=Distance(a,s,r,b,start,length,cap);
        if(distance<=cap)return Hit(s,r,start,start+length,distance);
      }
    }
    // For source lengths >=15, a qualifying alignment necessarily consumes
    // >=12 output tokens. Search ALL source starts and output substring ends.
    // Two additive objectives cover 5*d <= max(ref_length, output_length):
    // (a) minimum edit distance, and (b) minimum (5*d - output_length).
    for(int s=0;s+15<=m;s++) {
      int[] pd=new int[n+1],cd=new int[n+1],ps=new int[n+1],cs=new int[n+1];
      int[] pc=new int[n+1],cc=new int[n+1],pe=new int[n+1],ce=new int[n+1],pt=new int[n+1],ct=new int[n+1];
      for(int j=0;j<=n;j++){ps[j]=j;pt[j]=j;}
      for(int r=1;s+r<=m;r++) {
        cd[0]=r;cs[0]=0;cc[0]=5*r;ce[0]=r;ct[0]=0;
        for(int j=1;j<=n;j++) {
          bool same=a[s+r-1]==b[j-1];
          int d=pd[j-1]+(same?0:1),start=ps[j-1];
          if(pd[j]+1<d){d=pd[j]+1;start=ps[j];}
          if(cd[j-1]+1<d){d=cd[j-1]+1;start=cs[j-1];}
          cd[j]=d;cs[j]=start;
          if(r>=15&&j-start>=12&&5*d<=Math.Max(r,j-start))return Hit(s,r,start,j,d);
          int cost=pc[j-1]+(same?-1:4),edits=pe[j-1]+(same?0:1),begin=pt[j-1];
          if(pc[j]+5<cost){cost=pc[j]+5;edits=pe[j]+1;begin=pt[j];}
          if(cc[j-1]+4<cost){cost=cc[j-1]+4;edits=ce[j-1]+1;begin=ct[j-1];}
          cc[j]=cost;ce[j]=edits;ct[j]=begin;
          if(r>=15&&j-begin>=12&&5*edits<=Math.Max(r,j-begin))return Hit(s,r,begin,j,edits);
        }
        var t=pd;pd=cd;cd=t;t=ps;ps=cs;cs=t;
        t=pc;pc=cc;cc=t;t=pe;pe=ce;ce=t;t=pt;pt=ct;ct=t;
      }
    }
    return null;
  }
}
