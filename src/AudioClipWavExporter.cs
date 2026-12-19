using System;
using System.IO;
using System.Text;
using System.Reflection;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    internal static class AudioClipWavExporter
    {
        private const int BitsPerSample = 16;
        private const int BytesPerSample = BitsPerSample / 8;
        private static readonly MethodInfo audioClipGetData = typeof(AudioClip).GetMethod("GetData", new[] { typeof(float[]), typeof(int) });

        internal static void Write(AudioClip clip, string path)
        {
            if (clip == null)
            {
                throw new ArgumentNullException(nameof(clip));
            }

            int channels = clip.channels;
            int frequency = clip.frequency;
            int totalFrames = clip.samples;
            ValidateFormat(channels, frequency, totalFrames);

            if (clip.loadState != AudioDataLoadState.Loaded && !clip.LoadAudioData())
            {
                throw new InvalidOperationException("Unity 无法加载当前 AudioClip 的样本数据：" + clip.name);
            }

            using (FileStream stream = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None))
            using (BinaryWriter writer = new BinaryWriter(stream, Encoding.UTF8))
            {
                WriteHeader(writer, channels, frequency, totalFrames);
                int framesPerChunk = Math.Max(1, frequency * 5);
                for (int offsetFrames = 0; offsetFrames < totalFrames; offsetFrames += framesPerChunk)
                {
                    int frameCount = Math.Min(framesPerChunk, totalFrames - offsetFrames);
                    float[] samples = new float[frameCount * channels];
                    if (!ReadSamples(clip, samples, offsetFrames))
                    {
                        throw new InvalidOperationException(
                            "Unity 无法读取当前 AudioClip；它可能采用了不可读的流式压缩：" + clip.name);
                    }

                    WriteSamples(writer, samples);
                }
            }
        }

        internal static void WriteFromSamples(
            string path,
            int channels,
            int frequency,
            float[] interleavedSamples)
        {
            if (interleavedSamples == null)
            {
                throw new ArgumentNullException(nameof(interleavedSamples));
            }
            if (channels <= 0 || interleavedSamples.Length % channels != 0)
            {
                throw new ArgumentException("PCM 样本数量必须能被声道数整除。", nameof(interleavedSamples));
            }

            int totalFrames = interleavedSamples.Length / channels;
            ValidateFormat(channels, frequency, totalFrames);
            using (FileStream stream = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None))
            using (BinaryWriter writer = new BinaryWriter(stream, Encoding.UTF8))
            {
                WriteHeader(writer, channels, frequency, totalFrames);
                WriteSamples(writer, interleavedSamples);
            }
        }

        private static void ValidateFormat(int channels, int frequency, int totalFrames)
        {
            if (channels <= 0 || channels > ushort.MaxValue)
            {
                throw new InvalidOperationException("AudioClip 声道数无效：" + channels);
            }
            if (frequency <= 0)
            {
                throw new InvalidOperationException("AudioClip 采样率无效：" + frequency);
            }
            if (totalFrames <= 0)
            {
                throw new InvalidOperationException("AudioClip 没有可导出的样本。");
            }

            long dataBytes = (long)totalFrames * channels * BytesPerSample;
            if (dataBytes > uint.MaxValue - 36L)
            {
                throw new InvalidOperationException("AudioClip 超过标准 WAV 的 4 GiB 限制。");
            }
        }

        private static void WriteHeader(BinaryWriter writer, int channels, int frequency, int totalFrames)
        {
            uint dataBytes = checked((uint)((long)totalFrames * channels * BytesPerSample));
            ushort blockAlign = checked((ushort)(channels * BytesPerSample));
            uint byteRate = checked((uint)(frequency * blockAlign));

            writer.Write(Encoding.ASCII.GetBytes("RIFF"));
            writer.Write(36u + dataBytes);
            writer.Write(Encoding.ASCII.GetBytes("WAVE"));
            writer.Write(Encoding.ASCII.GetBytes("fmt "));
            writer.Write(16u);
            writer.Write((ushort)1);
            writer.Write((ushort)channels);
            writer.Write((uint)frequency);
            writer.Write(byteRate);
            writer.Write(blockAlign);
            writer.Write((ushort)BitsPerSample);
            writer.Write(Encoding.ASCII.GetBytes("data"));
            writer.Write(dataBytes);
        }
        private static bool ReadSamples(AudioClip clip, float[] samples, int offsetFrames)
        {
            MethodInfo method = audioClipGetData ?? throw new MissingMethodException(typeof(AudioClip).FullName, "GetData(Single[], Int32)");
            return (bool)method.Invoke(clip, new object[] { samples, offsetFrames });
        }

        private static void WriteSamples(BinaryWriter writer, float[] samples)
        {
            foreach (float value in samples)
            {
                float clamped = Math.Max(-1f, Math.Min(1f, value));
                short pcm = clamped < 0f
                    ? (short)Math.Round(clamped * 32768f)
                    : (short)Math.Round(clamped * 32767f);
                writer.Write(pcm);
            }
        }
    }
}