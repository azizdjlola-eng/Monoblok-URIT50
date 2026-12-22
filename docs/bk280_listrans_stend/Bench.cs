using System; using System.Threading; using System.Collections.Generic; using System.Text; using CRYSTAL;
public class Bench {
  static readonly object L = new object();
  public static StringBuilder Out = new StringBuilder();
  static DateTime t0 = DateTime.Now;
  public static void W(string s){ lock(L){ Out.AppendLine(((DateTime.Now-t0).TotalMilliseconds).ToString("F0").PadLeft(7)+"  "+s);} }
  const string VT="\x0b", FS="\x1c\r";
  static string Ts(){ return DateTime.Now.ToString("yyyyMMddHHmmss"); }
  public static string Qry(string sid){ return VT+"MSH|^~\\&|BIOBASE|BK-280|||"+Ts()+"||QRY^Q02|1|P|2.3.1||||||ASCII|||\rQRD|"+Ts()+"|R|D|1|||RD|"+sid+"|OTH|||T|\rQRF|BK-280|20261222000000|"+Ts()+"|||RCT|COR|ALL||\r"+FS; }
  public static string AckQ03(){ return VT+"MSH|^~\\&|BIOBASE|BK-280|||"+Ts()+"||ACK^Q03|1|P|2.3.1||||||ASCII|||\rMSA|AA|1|Message accepted|||0|\r"+FS; }
  public static string Oru(int n, string sid){ return VT+"MSH|^~\\&|BIOBASE|BK-200|||"+Ts()+"||ORU^R01|"+n+"|P|2.3.1||||0||ASCII|||\rPID|"+n+"||||Bemor "+n+"|||M|||||||||||||||||||||||\rOBR|"+n+"|"+sid+"|"+n+"|BIOBASE^BK-200|N|"+Ts()+"|"+Ts()+"||||||||serum|1000||||||||||||||||||||||||||||||||\rOBX|0|NM|236|ALT|32.2|U/L|0~41|N|||||32.2|"+Ts()+"||1000||\r"+FS; }

  public class Form {
    public string Name; public Listrans Lt; public AutoResetEvent Got = new AutoResetEvent(false);
    public List<string> Dsr = new List<string>(); public int Other;
    public Form(string n){ Name=n; Lt=new Listrans(); Lt.DataReceived += OnData; }
    void OnData(string s){
      int i=s.LastIndexOf("|RD|"); string sid="?";
      if(s.Contains("DSR^Q03")){ int q=s.IndexOf("QRD|"); if(q>=0){ var f=s.Substring(q).Split('|'); if(f.Length>8) sid=f[8]; } lock(Dsr) Dsr.Add(sid); W(Name+" <= DSR "+sid); Got.Set(); }
      else { Other++; W(Name+" <= dispatch (not DSR) len="+s.Length); }
    }
    public void Send(string text, string what){ W(Name+" => "+what); Lt.sendHex(text, "ASCII"); }
  }

  // Analyzer forms: S = frmSampleInput (LIS button), R = frmSwatchTest (real-time results).
  // Returns summary string.
  public static string Run(int port, int resultsBetween, int queries, bool newFormForPhaseC, int rounds){
    typeof(Listrans).Assembly.GetType("CRYSTAL.dataDeal.frmAll").GetField("Encoding_format", System.Reflection.BindingFlags.Static|System.Reflection.BindingFlags.Public|System.Reflection.BindingFlags.NonPublic).SetValue(null, "ASCII");
    var S = new Form("S"); var R = new Form("R");
    S.Lt.open("127.0.0.1", port); Thread.Sleep(300);
    W("open Isopen="+S.Lt.Isopen);
    int first=0, total=0, late=0, lost=0, wrong=0; int res=0; int sidN=100;
    Form cur = S;
    for(int round=0; round<rounds; round++){
      for(int k=0;k<queries;k++){
        string sid="2612221"+(sidN++).ToString("D5");
        cur.Send(Qry(sid), "QRY "+sid); total++;
        bool ok=false; DateTime t=DateTime.Now; bool firstTry=false;
        while((DateTime.Now-t).TotalMilliseconds<9000){
          if(cur.Got.WaitOne(100)){ lock(cur.Dsr){ if(cur.Dsr.Contains(sid)){ ok=true; break; } } }
        }
        double ms=(DateTime.Now-t).TotalMilliseconds;
        if(ok && ms<2400) { first++; firstTry=true; }
        else if(ok) late++; else lost++;
        W("   result "+sid+": "+(ok?(firstTry?"1-urinish":"kech"):"YO'Q")+" "+ms.ToString("F0")+" ms");
        if(ok){ Thread.Sleep(150); cur.Send(AckQ03(), "ACK^Q03"); Thread.Sleep(150); }
      }
      for(int j=0;j<resultsBetween;j++){ res++; R.Send(Oru(res, "2612221"+(sidN-1).ToString("D5")), "ORU#"+res); Thread.Sleep(250); }
      if(newFormForPhaseC){ cur = new Form("S"+(round+2)); }
      Thread.Sleep(400);
    }
    foreach(var f in new[]{S,R}) lock(f.Dsr) if(f!=cur || true) { if(f.Name=="R") wrong+=f.Dsr.Count; }
    string sum="SUMMARY total="+total+" first="+first+" late="+late+" lost="+lost+" dsr_to_R="+wrong+" R_other_dispatch="+R.Other;
    W(sum);
    try{ S.Lt.close(); }catch{}
    return sum;
  }
}
