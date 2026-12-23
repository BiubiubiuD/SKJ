package local.skj;

import java.time.LocalDateTime;
import java.util.Locale;
import java.util.UUID;

enum Protocol {
    TOILET;
    final UUID service = UUID.fromString("0000ffa0-0000-1000-8000-00805f9b34fb");
    final UUID write = UUID.fromString("0000ffa1-0000-1000-8000-00805f9b34fb");
    final UUID notifyId = UUID.fromString("0000ffa2-0000-1000-8000-00805f9b34fb");
    byte[] stop() { return toilet(0x09, 0); }
    byte[] query() { return toilet(0xff, 0); }

    private static byte checksum(byte[] frame, int offset) {
        int sum = 0;
        for (int index = offset; index < offset + 7; index++) sum += frame[index];
        return (byte) sum;
    }

    static byte[] toilet(int command, int value) {
        byte[] frame = {(byte) 0xaa, 8, 2, (byte) command, (byte) value, 0, 0, 0};
        frame[7] = checksum(frame, 0);
        return frame;
    }

    private static String heat(int value) {
        return switch ((value >> 5) & 7) {
            case 0 -> "关";
            case 1 -> "34°";
            case 2 -> "37°";
            case 3 -> "40°";
            default -> "未知";
        };
    }

    static final class Readings {
        String first, second;
        private final String[] reports = new String[6];

        String details() {
            StringBuilder text = new StringBuilder();
            for (String line : reports) {
                if (line != null) {
                    if (text.length() > 0) text.append("\n");
                    text.append(line);
                }
            }
            return text.length() == 0 ? "暂无设备回报" : text.toString();
        }

        Boolean seated;
        long seatedAt;
        boolean accept(byte[] data) {
            boolean updated = false;
            for (int offset = 0; offset + 8 <= data.length; offset += 8) {
                if (data[offset] != (byte) 0xaa || data[offset + 1] != 8 ||
                        data[offset + 2] != (byte) 0x88 || data[offset + 7] != checksum(data, offset)) continue;
                int field = data[offset + 3];
                int one = data[offset + 4] & 255, two = data[offset + 5] & 255, three = data[offset + 6] & 255;
                if (field == 1) {
                    seated = (one & 2) != 0;
                    seatedAt = System.nanoTime();
                    first = ((one & 2) != 0 ? "已入座" : "未入座") + ((two & 4) != 0 ? " · 夜灯开" : " · 夜灯关");
                    reports[0] = first + ((one & 4) != 0 ? " · 语音开" : " · 语音关");
                } else if (field == 2) {
                    second = "水温 " + heat(one) + " · 座温 " + heat(two);
                    int wind = (one >> 2) & 7;
                    String air = wind == 0 ? "关" : wind <= 3 ? (35 + wind * 5) + "°" : "未知";
                    reports[1] = second + " · 风温 " + air + "\n水压档 " + ((two >> 2) & 7)
                            + "    灯光亮度 " + (three >> 4) * 10 + "%";
                } else if (field == 3) {
                    reports[2] = "雷达档 " + (three >> 4) + "    关盖延时 " + (three & 15)
                            + " 秒\n疑似滤芯余量（待核实）    水 " + two + "% · 空气 " + one + "%";
                } else if (field == 4) {
                    reports[3] = "盖板力度  开 " + (one >> 4) + " / 关 " + (two >> 4)
                            + "    座圈  开 " + (one & 15) + " / 关 " + (two & 15);
                } else if (field == 5) {
                    reports[4] = "气泡档 " + (one >> 4) + "    大冲上下 " + (two >> 4) + "/" + (one & 15)
                            + "    小冲上下 " + (two & 15) + "/" + (three >> 4);
                } else if (field == 6) {
                    reports[5] = "脚感距离 " + (one & 15) + " cm    杀菌时间 " + (three >> 4) + " 分钟";
                } else continue;
                updated = true;
            }
            return updated;
        }

        String display() {
            if (first == null) return second == null ? "等待设备回报" : second;
            return second == null ? first : first + " · " + second;
        }
    }
}
