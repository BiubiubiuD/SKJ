package local.skj;
public class ProtocolCheck {
  public static void main(String[] args) {
    byte[] b=Protocol.toilet(0xff,0);
    if(b.length!=8 || (b[7]&255)!=0xb3) throw new AssertionError("checksum");
    Protocol.Readings r=new Protocol.Readings();
    byte[] status={(byte)0xaa,8,(byte)0x88,1,2,0,0,0};
    for(int i=0;i<7;i++) status[7]+=status[i];
    if(!r.accept(status) || !Boolean.TRUE.equals(r.seated)) throw new AssertionError("status");
    status[7]++;
    if(r.accept(status)) throw new AssertionError("bad checksum accepted");
    System.out.println("protocol synthetic fixture checks passed");
  }
}
