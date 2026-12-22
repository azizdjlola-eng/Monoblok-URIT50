using System;
public static class BenchMain {
  public static int Main(string[] a){
    int port=int.Parse(a[0]), res=int.Parse(a[1]), q=int.Parse(a[2]), rounds=int.Parse(a[3]); bool nf=a.Length>4 && a[4]=="new";
    try{ Bench.Run(port,res,q,nf,rounds); }catch(Exception e){ Bench.W("ERR "+e); }
    Console.Out.Write(Bench.Out.ToString()); Console.Out.Flush();
    Environment.Exit(0); return 0;
  }
}
